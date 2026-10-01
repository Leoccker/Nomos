import { createRoot } from 'react-dom/client'
import { App } from './App'
import '@fontsource-variable/literata'
import '@fontsource/ibm-plex-sans/400.css'
import '@fontsource/ibm-plex-sans/600.css'
import '@fontsource/ibm-plex-sans/700.css'
import '@fontsource/ibm-plex-mono/400.css'
import './index.css'

createRoot(document.getElementById('root')!).render(<App />)
