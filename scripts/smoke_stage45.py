"""Disposable integration smoke for hybrid retrieval, citations and case isolation.

Start Compose with docker-compose.test-embeddings.yml and import/index the corpus first.
The deterministic test vectors verify wiring only, never ranking quality.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import secrets
import subprocess
from pathlib import Path
from urllib.request import Request, urlopen

from smoke_stage23 import BASE, call, expect, wait_version


ROOT = Path(__file__).resolve().parents[1]


def compose(project, *args, input_data=None):
    command = ["docker", "compose", "-p", project, "-f", "docker-compose.yml",
               "-f", "docker-compose.test-embeddings.yml", *args]
    result = subprocess.run(command, cwd=ROOT, input=input_data, capture_output=True, check=False)
    if result.returncode:
        raise AssertionError((args, result.stderr.decode(errors="replace")[-2000:]))
    return result.stdout.decode(errors="replace")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    args = parser.parse_args()
    password = "Stage45-" + secrets.token_urlsafe(18)
    email = f"stage45-{secrets.token_hex(5)}@example.org"
    compose(args.project, "run", "-T", "--rm", "admin", "create-user", "--email", email,
            "--password-stdin", input_data=(password + "\n").encode())
    token = expect(*call("/api/v1/auth/login", method="POST",
                         payload={"email": email, "password": password}), 200)["access_token"]
    user_id = expect(*call("/api/v1/auth/me", token=token), 200)["id"]
    secret_case = expect(*call("/api/v1/cases", method="POST", token=token,
                               payload={"title": "Sigiloso", "is_confidential": True}), 201)["id"]
    normal_case = expect(*call("/api/v1/cases", method="POST", token=token,
                               payload={"title": "Normal", "is_confidential": False}), 201)["id"]
    listed = expect(*call("/api/v1/cases", token=token), 200)
    assert all(item["is_owner"] for item in listed if item["id"] in {secret_case, normal_case})
    marker = "marcadorjuridicounico" + secrets.token_hex(6)
    source = f"O documento deste caso registra {marker} e a garantia de defesa constitucional."
    uploaded = expect(*call(f"/api/v1/cases/{secret_case}/documents", method="POST", token=token,
                            raw=source.encode(), headers={"Content-Type": "text/plain",
                                                          "X-Filename": "prova.txt"}), 202)
    assert wait_version(secret_case, uploaded["document_id"], uploaded["version_id"], token)["processing_status"] == "ready"
    secret = expect(*call(f"/api/v1/cases/{secret_case}/chat", method="POST", token=token,
                          payload={"question": f"O que consta sobre {marker} e defesa constitucional?",
                                   "scope": "case"}), 200)
    assert secret["status"] == "evidence_only" and secret["generator_status"] == "local_only", secret
    assert any(marker in item["excerpt"] for item in secret["citations"]), secret
    citation = secret["citations"][0]
    assert citation["source_version_id"] == uploaded["version_id"]
    assert citation["content_sha256"] and citation["chunk_id"]
    assert citation["quoted_text"] == citation["excerpt"]
    target = expect(*call(f"/api/v1/cases/{secret_case}/chat/citations/{citation['id']}", token=token), 200)
    assert target == citation
    [saved_chat] = expect(*call(f"/api/v1/cases/{secret_case}/chat", token=token), 200)
    assert saved_chat["id"] == secret["chat_id"] and marker in saved_chat["title"], saved_chat
    secret_chat = f"/api/v1/cases/{secret_case}/chat/{secret['chat_id']}"
    [reopened] = expect(*call(secret_chat, token=token), 200)
    assert reopened["id"] == secret["id"], reopened
    assert sorted(reopened["citations"], key=lambda item: item["id"]) == \
        sorted(secret["citations"], key=lambda item: item["id"])
    expect(*call(f"/api/v1/cases/{secret_case}/chat/{secret['id']}/feedback", method="POST",
                 token=token, payload={"vote": "useful"}), 201)
    other = expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token,
                         payload={"question": f"O que consta sobre {marker}?", "scope": "case"}), 200)
    assert other["status"] == "insufficient_basis" and not other["citations"], other
    assert isinstance(other["nearest_topics"], list)
    assert expect(*call(f"/api/v1/cases/{normal_case}/chat", token=token), 200)[0]["id"] == other["chat_id"]
    # Holding the id of another case's chat opens, deletes or continues nothing.
    foreign = f"/api/v1/cases/{normal_case}/chat/{secret['chat_id']}"
    expect(*call(foreign, token=token), 404)
    expect(*call(foreign, method="DELETE", token=token), 404)
    expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token,
                 payload={"question": "dignidade da pessoa humana", "chat_id": secret["chat_id"]}), 404)
    expect(*call(f"/api/v1/cases/{normal_case}/chat/{other['id']}/feedback", method="POST",
                 token=token, payload={"vote": "not_useful"}), 201)
    expect(*call(f"/api/v1/cases/{normal_case}/chat/citations/{citation['id']}", token=token), 404)
    # A second question stays in the chat; deleting it removes messages, citations and feedback for good.
    more = expect(*call(f"/api/v1/cases/{secret_case}/chat", method="POST", token=token,
                        payload={"question": f"Repita o que consta sobre {marker} e defesa constitucional.",
                                 "scope": "case", "chat_id": secret["chat_id"]}), 200)
    assert more["chat_id"] == secret["chat_id"]
    assert [item["id"] for item in expect(*call(secret_chat, token=token), 200)] == [more["id"], secret["id"]]
    kept = expect(*call(f"/api/v1/cases/{secret_case}/chat", method="POST", token=token,
                        payload={"question": f"Outro chat sobre {marker}?", "scope": "case"}), 200)
    expect(*call(secret_chat, method="DELETE", token=token), 204)
    expect(*call(secret_chat, token=token), 404)
    expect(*call(secret_chat, method="DELETE", token=token), 404)
    expect(*call(f"/api/v1/cases/{secret_case}/chat/citations/{citation['id']}", token=token), 404)
    assert [item["id"] for item in expect(*call(f"/api/v1/cases/{secret_case}/chat", token=token), 200)] == [kept["chat_id"]]
    left = compose(args.project, "exec", "-T", "db", "psql", "-U", "nomos_admin", "-d", "nomos", "-Atc",
                   f"""SELECT (SELECT count(*) FROM chat_message WHERE case_id='{secret_case}'),
                   (SELECT count(*) FROM chat_feedback WHERE case_id='{secret_case}'),
                   (SELECT count(*) FROM chat_citation c WHERE case_id='{secret_case}'
                    AND message_id<>'{kept['id']}')""").strip()
    assert left == "1|0|0", left
    events = [item["operation"] for item in expect(*call(f"/api/v1/cases/{secret_case}/auditoria", token=token), 200)]
    assert events.count("chat.delete") == 1, events
    public = expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token,
                          payload={"question": "dignidade da pessoa humana", "scope": "public"}), 200)
    assert public["status"] == "evidence_only" and public["generator_status"] == "unconfigured", public
    law = expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token,
                       payload={"question": "O que diz o art. 57 do CDC?", "scope": "public"}), 200)
    assert law["status"] == "evidence_only", law
    first = law["citations"][0]
    assert (first["norm"], first["article_ref"], first["label"]) == ("cdc", "57", "CDC, Art. 57"), first
    assert expect(*call(f"/api/v1/corpus/versions/{first['source_version_id']}"), 200)["norm_label"] == "CDC"
    # The same article on two dates: each answer quotes the wording of its day, and never another.
    def seventh(**extra):
        return expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token, payload={
            "question": "O que diz o art. 7 da CF sobre trabalhador rural?", "scope": "public", **extra}), 200)
    for day, source in (("1999-06-01", "EC 20/1998"), ("2010-01-01", "EC 53/2006")):
        dated = seventh(as_of=day)
        assert dated["as_of"] == day and dated["status"] == "evidence_only", dated
        found = [item for item in dated["citations"] if (item["norm"], item["article_ref"]) == ("cf", "7")]
        assert found and {item["fonte_alteracao"] for item in found} == {source}, dated
        assert all(item["valid_from"] <= day < item["valid_to"] for item in found), found
    assert all(item["valid_to"] is None for item in seventh()["citations"])
    written = seventh(question="O que dizia o art. 7 da CF em 1999 sobre trabalhador rural?")
    assert written["as_of"] == "1999-12-31" and "31/12/1999" in written["wording_warning"], written
    assert {item["fonte_alteracao"] for item in written["citations"] if item["article_ref"] == "7"} == {"EC 20/1998"}, written
    missing = expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token, payload={
        "question": "O que diz o art. 103-A da CF?", "scope": "public", "as_of": "1999-06-01"}), 200)
    assert not any(item["article_ref"] == "103-A" for item in missing["citations"]), missing
    assert "ainda não existia nessa data" in missing["notice"], missing
    expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token,
                 payload={"question": "Qual o prazo?", "as_of": "1988-10-04"}), 422)
    unsettled = expect(*call("/api/v1/corpus/articles/6?norm=cf&as_of=2015-10-01"), 200)
    assert (unsettled["legal_status"], unsettled["text"]) == ("sem_vigencia", ""), unsettled
    expect(*call(f"/api/v1/cases/{normal_case}/laws", method="POST", token=token,
                 payload={"source_version_id": unsettled["source_version_id"]}), 404)
    sumula = expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token,
                          payload={"question": "O que diz a Súmula Vinculante 11 sobre algemas?", "scope": "public"}), 200)
    assert sumula["status"] == "evidence_only", sumula
    first = sumula["citations"][0]
    assert first["label"] == "STF, Súmula Vinculante 11" and "uso de algemas" in first["quoted_text"], first
    saved = expect(*call(f"/api/v1/cases/{normal_case}/laws", method="POST", token=token,
                         payload={"source_version_id": int(first["source_version_id"])}), 200)
    assert (saved["unit"], saved["article_ref"]) == ("Súmula Vinculante", "11"), saved
    expect(*call(f"/api/v1/cases/{normal_case}/laws/{first['source_version_id']}", method="DELETE", token=token), 204)
    stj = expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token,
                       payload={"question": "O que diz a Súmula 7 do STJ sobre reexame de prova?", "scope": "public"}), 200)
    first = stj["citations"][0]
    assert first["label"] == "STJ, Súmula 7" and "reexame de prova" in first["quoted_text"], stj
    cancelled = expect(*call("/api/v1/corpus/articles/9?norm=sv"), 200)
    assert cancelled["source_status"] == "revogado" and cancelled["text"].startswith("Súmula Vinculante 9 (cancelada)"), cancelled
    question = expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token,
                            payload={"question": "O que diz a Súmula Vinculante 9?", "scope": "public"}), 200)
    # Out of the search, but asked by number: the excerpt that says it was cancelled comes first.
    first = question["citations"][0]
    assert question["status"] == "evidence_only" and first["label"] == "STF, Súmula Vinculante 9", question
    assert first["quoted_text"].startswith("Súmula Vinculante 9 (cancelada)"), first
    assert expect(*call(f"/api/v1/corpus/versions/{first['source_version_id']}"), 200)["source_status"] == "revogado"
    # A súmula has no verified period: a dated question still finds it, and a warning says the text is today's.
    dated = expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token, payload={
        "question": "O que diz a Súmula Vinculante 11 sobre algemas?", "scope": "public", "as_of": "2010-01-01"}), 200)
    assert dated["citations"][0]["label"] == "STF, Súmula Vinculante 11", dated
    assert dated["wording_warning"].startswith("O Nomos não tem a redação de 01/01/2010 (STF"), dated
    stream_request = Request(BASE + f"/api/v1/cases/{normal_case}/chat/stream",
                             data=json.dumps({"question": "dignidade da pessoa humana", "scope": "public"}).encode(),
                             headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                             method="POST")
    with urlopen(stream_request, timeout=25) as stream:
        events = stream.read().decode()
    assert events.index("event: progress") < events.index("event: result")
    assert "event: answer_chunk" not in events
    situation = expect(*call(f"/api/v1/cases/{normal_case}/chat", method="POST", token=token,
                             payload={"question": "Uma pessoa invoca a dignidade da pessoa humana",
                                      "scope": "public", "mode": "situacao"}), 200)
    assert situation["mode"] == "situacao" and situation["status"] == "evidence_only", situation
    assert expect(*call(f"/api/v1/cases/{normal_case}/auditoria", token=token), 200)
    cf = next(item for item in public["citations"] if item["source_type"] == "legislation")
    version = expect(*call(f"/api/v1/corpus/versions/{cf['source_version_id']}"), 200)
    assert version["source_version_id"] == int(cf["source_version_id"])
    assert version["article_ref"] == cf["article_ref"]
    laws = f"/api/v1/cases/{normal_case}/laws"
    assert expect(*call(laws, token=token), 200) == []
    saved = expect(*call(laws, method="POST", token=token,
                         payload={"source_version_id": int(cf["source_version_id"])}), 200)
    assert saved.pop("created") is True, saved
    assert saved["norm"] == cf["norm"] and saved["article_ref"] == cf["article_ref"], saved
    again = expect(*call(laws, method="POST", token=token,
                         payload={"source_version_id": int(cf["source_version_id"])}), 200)
    assert again.pop("created") is False and again == saved, again
    assert expect(*call(laws, token=token), 200) == [saved]
    assert saved["note"] == "" and saved["text_changed"] is False, saved
    note_url = f"{laws}/{saved['source_version_id']}"
    assert expect(*call(note_url, method="PATCH", token=token, payload={"note": "Fundamenta o pedido."}), 200)["note"] == "Fundamenta o pedido."
    assert expect(*call(laws, token=token), 200)[0]["note"] == "Fundamenta o pedido."
    # A fragment appends that line of the official text to the note, only once.
    for _ in range(2):
        noted = expect(*call(laws, method="POST", token=token,
                             payload={"source_version_id": int(cf["source_version_id"]), "fragment": 0}), 200)
        assert noted["note"].startswith("Fundamenta o pedido.\n") and noted["note"].count("\n") == 1, noted
    expect(*call(laws, method="POST", token=token,
                 payload={"source_version_id": int(cf["source_version_id"]), "fragment": 9999}), 422)
    expect(*call(note_url, method="PATCH", token=token, payload={"note": "x" * 2001}), 422)
    assert expect(*call(f"/api/v1/cases/{secret_case}/laws", token=token), 200) == []
    expect(*call(f"{laws}/{saved['source_version_id']}", method="DELETE", token=token), 204)
    assert expect(*call(laws, token=token), 200) == []
    expect(*call(f"{laws}/{saved['source_version_id']}", method="DELETE", token=token), 404)
    expect(*call(laws, method="POST", token=token, payload={"source_version_id": 0}), 404)
    expect(*call(laws, method="POST", token=token, payload={"source_version_id": "x"}), 422)
    spy = """import sys
from uuid import UUID
import nomos.api.chat as chat
from nomos.security.context import RequestContext
calls=[]
chat.hosted_answer=lambda *args,**kwargs: calls.append(args) or {}
result=chat._ask(UUID(sys.argv[1]),chat.Ask(question='defesa constitucional',scope='case'),
                 RequestContext(UUID(sys.argv[2]),UUID(int=0)))
assert result['confidential'] and result['generator_status']=='local_only' and not calls
print('zero hosted calls in confidential mode')
"""
    assert "zero hosted calls" in compose(args.project, "exec", "-T", "api", "python", "-c",
                                         spy, secret_case, user_id)
    generated = """import sys
import os
from uuid import UUID
import nomos.api.chat as chat
from nomos.security.context import RequestContext
os.environ['NOMOS_HOSTED_EGRESS_APPROVED']='true'
def fake(question,context,policy,allow_search,thinking=None):
 policy.authorize()
 if allow_search:
  return {'action':'search','queries':['dignidade da pessoa humana'],'resposta':'','citacoes':[]}
 item=context['resultados_busca'][0]
 return {'action':'answer','resposta':'A Constituição trata da dignidade da pessoa humana [1].\\n\\nUma lei inventada garante tudo [2].',
         'citacoes':[{'n':1,'fonte':item['id'],'trecho':item['texto'][:60]},
                     {'n':2,'fonte':item['id'],'trecho':'Afirmação inventada sem apoio na fonte.'}]}
chat.hosted_answer=fake
result=chat._ask(UUID(sys.argv[1]),chat.Ask(question='dignidade da pessoa humana',scope='public'),
                 RequestContext(UUID(sys.argv[2]),UUID(int=0)))
assert result['status']=='answered' and len(result['claims'])==1
assert result['claims'][0]['citation_id'] in {item['id'] for item in result['citations']}
print('only verified claim persisted')
"""
    assert "only verified claim" in compose(args.project, "exec", "-T", "api", "python", "-c",
                                            generated, normal_case, user_id)
    chats = """import os,sys
from uuid import UUID
from fastapi import HTTPException
import nomos.api.chat as chat
from nomos.security.context import RequestContext
from nomos.security.delete import delete_chat
os.environ['NOMOS_HOSTED_EGRESS_APPROVED']='true'
case,user=UUID(sys.argv[1]),RequestContext(UUID(sys.argv[2]),UUID(int=0))
sent=[]
def fake(question,context,policy,allow_search,thinking=None):
 sent.append([item['pergunta'] for item in context['historico']])
 return {'action':'answer','resposta':'','citacoes':[]}
chat.hosted_answer=fake
def ask(question,chat_id=None):
 return UUID(chat._ask(case,chat.Ask(question=question,scope='case',chat_id=chat_id),user)['chat_id'])
first=ask('pergunta um')
second=ask('pergunta dois')
ask('segue o primeiro',first)
assert sent==[[],[],['pergunta um']],sent
# Deleted by another connection while the answer is being generated: it neither waits nor comes back.
def deleting(*args,**kwargs):
 delete_chat(user,case,first)
 return {'action':'answer','resposta':'','citacoes':[]}
chat.hosted_answer=deleting
try:
 ask('ainda existe?',first)
except HTTPException as error:
 assert error.status_code==404
else:
 raise AssertionError('answer saved in a deleted chat')
listed=[item['id'] for item in chat.list_chats(case,user)]
assert second in listed and first not in listed
print('history per chat, deletion wins over generation')
"""
    assert "deletion wins over generation" in compose(args.project, "exec", "-T", "api", "python", "-c",
                                                       chats, normal_case, user_id)

    def usage(statement):
        return compose(args.project, "exec", "-T", "db", "psql", "-U", "nomos_admin", "-d", "nomos", "-Atqc", statement).strip()

    def question():
        return call(f"/api/v1/cases/{secret_case}/chat", method="POST", token=token,
                    payload={"question": f"O que consta sobre {marker}?", "scope": "case"})

    # One question left today: of five at once, one is answered. Another plan raises the quota; the month still ends it,
    # and what was asked last month does not count.
    today = "(now() AT TIME ZONE 'America/Sao_Paulo')::date"
    assert int(usage(f"SELECT questions FROM chat_usage WHERE user_id='{user_id}' AND day={today}")) > 5
    usage(f"UPDATE chat_usage SET questions=24 WHERE user_id='{user_id}' AND day={today}")
    with ThreadPoolExecutor(5) as pool:
        answers = list(pool.map(lambda _: question(), range(5)))
    assert sorted(status for status, _ in answers) == [200, 429, 429, 429, 429], answers
    assert "25 perguntas de hoje do plano Essencial" in next(body for status, body in answers if status == 429)["detail"]
    compose(args.project, "run", "-T", "--rm", "admin", "set-plan", "--email", email, "--plan", "profissional")
    try:
        compose(args.project, "run", "-T", "--rm", "admin", "set-plan", "--email", email, "--plan", "inexistente")
    except AssertionError as error:
        assert "user or plan not found" in str(error), error
    else:
        raise AssertionError("unknown plan accepted")
    usage(f"INSERT INTO chat_usage VALUES('{user_id}',date_trunc('month',{today})::date-1,1000)")
    expect(*question(), 200)
    usage(f"UPDATE plan SET monthly_questions=70 WHERE key='profissional';"
          f"UPDATE chat_usage SET questions=70 WHERE user_id='{user_id}' AND day={today}")
    try:
        with urlopen(stream_request, timeout=25) as stream:
            blocked = stream.read().decode()
    finally:
        usage("UPDATE plan SET monthly_questions=1000 WHERE key='profissional'")
    assert "event: error" in blocked and "event: result" not in blocked, blocked
    detail = json.loads(blocked.split("event: error\ndata: ")[1])["detail"]
    assert "70 perguntas deste mês do plano Profissional" in detail, detail
    # The administrator plan has no quota, but its questions are still counted.
    compose(args.project, "run", "-T", "--rm", "admin", "set-plan", "--email", email, "--plan", "administrador")
    usage(f"UPDATE chat_usage SET questions=5000 WHERE user_id='{user_id}' AND day={today}")
    expect(*question(), 200)
    assert usage(f"SELECT questions FROM chat_usage WHERE user_id='{user_id}' AND day={today}").strip() == "5001"
    print("Stage 4/5 smoke passed: vector retrieval, citations, saved chats, feedback, isolation, egress, quota")


if __name__ == "__main__":
    main()
