"""Read-only public retrieval ablations; never loads the final holdout or calls generation."""
import argparse
from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

from sqlalchemy import text
from comparar_embeddings import CASES
from nomos.db import get_engine
from nomos.retrieval.embedding_client import embed
from nomos.retrieval.glossary import expand_for_scoring, load_glossary
from nomos.retrieval.eval_dataset import EvalExample, load_eval_examples
from nomos.retrieval.evidence_menu import build_menu
from nomos.retrieval.experiments import ExperimentPolicy, evaluate_policy, policy_config, summarize, write_report
from nomos.retrieval.public_candidates import collect_public
from nomos.retrieval.query import article_reference, contains_expression, quoted_expressions
from nomos.retrieval.ranking import RetrievalConfig, fuse, passage_profile
from nomos.retrieval.reranker import rerank
from nomos.retrieval.reranker_evaluate import choose_threshold, topical_threshold
from nomos.retrieval.trace import RetrievalTrace

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=ROOT/'backend/data/eval/review_queue.json')
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--allow-draft', action='store_true')
    parser.add_argument('--glossary', action='store_true', help='Enable the doctrinal glossary list in fusion')
    parser.add_argument('--glossary-pin', action='store_true', help='Keep glossary hits ahead of reranker scores (implies --glossary)')
    parser.add_argument('--glossary-meaning', action='store_true', help='Append glossary statutory wording to the reranker query (implies --glossary)')
    parser.add_argument('--glossary-approval', action='store_true', help='Approve options holding the statutory anchor of a glossary term in the question (implies --glossary)')
    parser.add_argument('--quote-rule', action='store_true', help='Pin and approve options containing a quoted expression')
    parser.add_argument('--budgets', type=int, nargs='+', default=[10,20,30], choices=[10,20,30])
    args = parser.parse_args()
    examples = load_eval_examples(args.dataset, allow_draft=args.allow_draft)
    if any(row.scope != 'public' for row in examples):
        raise ValueError('This comparator only exports public examples')
    exploratory = [EvalExample(f'exploratory-{n}', 'development', question, True, norm=norm,
                              article_ref=article, evidence_anchor=anchor, review_status='draft')
                   for n, (question,norm,article,anchor) in enumerate(CASES,1)]
    all_examples = examples + exploratory
    base = RetrievalConfig(glossary_enabled=args.glossary or args.glossary_pin or args.glossary_meaning or args.glossary_approval,
                           glossary_pin=args.glossary_pin, glossary_meaning=args.glossary_meaning,
                           glossary_approval=args.glossary_approval,
                           quote_rule=args.quote_rule)
    records = {}; identity = None
    with get_engine().begin() as conn:
        conn.execute(text('SET TRANSACTION READ ONLY'))
        embedding = embed(['identidade'], kind='query')
        index = conn.execute(text('SELECT id,chunker_version,source_sha256 FROM retrieval_index WHERE active '
                                  'AND embedding_model=:model AND embedding_revision=:revision'),
                             {'model':embedding.model,'revision':embedding.revision}).mappings().one()
        for number, example in enumerate(all_examples,1):
            trace = RetrievalTrace(); started = time.perf_counter()
            encoded = embed([example.question], kind='query')
            trace.timings['embedding'] = time.perf_counter()-started
            if (encoded.model,encoded.revision) != (embedding.model,embedding.revision):
                raise RuntimeError('Embedding identity changed')
            started = time.perf_counter()
            collected = collect_public(conn,example.question,index_id=str(index.id),vector=encoded.vectors[0],config=base)
            trace.timings['sql'] = time.perf_counter()-started
            trace.record('initial',collected.union())
            trace.record('glossary',collected.glossary)
            started = time.perf_counter()
            fused = fuse(collected.lexical,collected.dense,exact=collected.exact,precise=collected.conjunctive,glossary=collected.glossary,
                         config=base,reference=article_reference(example.question))
            trace.timings['fusion'] = time.perf_counter()-started
            trace.record('fusion',fused)
            started = time.perf_counter()
            ranked = rerank(example.question,fused,scoring_query=expand_for_scoring(example.question,load_glossary())
                            if base.glossary_meaning else None)
            trace.timings['reranking'] = time.perf_counter()-started
            by_id = {item.id:item for item in ranked}
            scored = [by_id[item.id] for item in fused if item.id in by_id]
            identities = {(score.model,score.revision) for item in scored for score in item.passage_scores}
            if len(identities)>1 or identity and identities and identities!={identity}:
                raise RuntimeError('Reranker identity changed')
            if identities: identity = next(iter(identities))
            expressions = quoted_expressions(example.question) if base.quote_rule else []
            pinned = frozenset({item.id for item in collected.glossary} if base.glossary_pin else set()) | {
                item.id for item in fused if contains_expression(item.citable_text(), expressions)}
            records[example.id] = (example,scored,trace,pinned)
            print(f'Measured {number}/{len(all_examples)}',file=sys.stderr,flush=True)
    if identity is None: raise ValueError('No scored calibration candidates')
    policies = [ExperimentPolicy(order,gate,budget,calibration) for budget in args.budgets
                for order in ('fusion','reranker') for gate, calibration in
                (('lexical','strict'),('passage','strict'),('passage','topical'))]
    output = []; configurations = {}; calibrations = {}; diagnostics = []
    for policy in policies:
        cfg = replace(base, passage_gate=policy.gate=='passage')
        # Each policy has its own score distribution and calibration. Exploration never enters this loop.
        samples = []
        if policy.gate=='passage':
            for example,scored,_,pinned in records.values():
                if example.split != 'calibration': continue
                result = evaluate_policy(example,scored,policy=policy,config=cfg,pinned=pinned)
                samples.append((example.supported,result['decision']['reranker_score'],example.vocabulary))
            # Strict blocks every calibration negative first; topical only blocks out-of-domain questions
            # and leaves near-corpus questions to the generator's own abstention.
            threshold = (topical_threshold([score for _,score,vocabulary in samples if vocabulary=='out_of_domain'])
                         if policy.calibration=='topical' else choose_threshold([(supported,score) for supported,score,_ in samples]))
            # The profile carries the policy identity, so the runtime refuses it under any other policy.
            profile = {f'{identity[0]}@{identity[1]}': {'public': passage_profile(
                policy_config(policy,cfg),threshold,objective=policy.calibration)}}
            cfg = replace(cfg, reranker_thresholds=profile)
            calibrations[policy.name] = {'objective':policy.calibration,'threshold':threshold,'samples':samples,
                'runtime_profile':profile,
                'closest_negative_margin': min((threshold-score for supported,score,_ in samples
                                                if not supported and score is not None),default=None)}
        configurations[policy.name] = {'policy':asdict(policy),'configuration':cfg.identity()}
        for example,scored,trace,pinned in records.values():
            result = evaluate_policy(example,scored,policy=policy,config=cfg,pinned=pinned)
            result['partition'] = 'exploratory' if example.id.startswith('exploratory-') else example.split
            output.append(result)
            trace.record('reranker_input',scored[:policy.candidate_limit])
            by_id={item.id:item for item in scored}; selected=[by_id[key] for key in result['top5_ids']]
            trace.record('top5',selected)
            trace.record_menu(selected,{item.id:[option.text for option in build_menu(item).options] for item in selected})
            diagnostics.append({'id':example.id,'policy':policy.name,'first_loss':trace.first_loss(
                example.norm,example.article_ref,example.evidence_anchor,approved=bool(result['approved_passage'])),
                'trace':trace.to_dict()})
    manifest_path=ROOT/'backend/data/manifests/constitution.json'
    manifest=json.loads(manifest_path.read_text())
    def git(*arguments):
        try: return subprocess.check_output(['git','-C',str(ROOT),*arguments],text=True,stderr=subprocess.DEVNULL).strip()
        except (OSError,subprocess.CalledProcessError): return None
    report={'data_class':'public','status':'exploratory; calibration is in-sample; human review required',
        'git_commit':git('rev-parse','HEAD'),'git_dirty':None if git('status','--porcelain') is None else bool(git('status','--porcelain')),
        'dataset_sha256':sha256(args.dataset.read_bytes()).hexdigest(),
        'manifest_sha256':sha256(manifest_path.read_bytes()).hexdigest(),'snapshot_sha256':manifest['source_sha256'],
        'index':dict(index),'embedding':{'model':embedding.model,'revision':embedding.revision},
        'reranker':identity,'hardware':{'machine':platform.machine(),'cpus':os.cpu_count()},
        'configurations':configurations,'calibrations':calibrations,'rows':output,'diagnostics':diagnostics,
        'scores':[{'id':example.id,'timings_seconds':trace.timings,'candidates':[
            {'id':item.id,'version':item.source_version_id,'menu':asdict(build_menu(item)),
             'scores':[asdict(score) for score in item.passage_scores]} for item in scored]}
            for example,scored,trace,_ in records.values()],
        'summary':{policy.name:{split:summarize([row for row in output if row['policy']==policy.name and row['partition']==split])
                               for split in ('development','calibration','exploratory')} for policy in policies}}
    report['index']['id']=str(report['index']['id'])
    print(write_report(report,args.output_dir))

if __name__=='__main__': main()
