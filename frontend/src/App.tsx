import BackendStatus from './components/BackendStatus'
import AccuracyPage from './pages/AccuracyPage'
import LogsPage from './pages/LogsPage'
import UploadPage from './pages/UploadPage'
import { accuracyPath, matchAccuracyPath, matchLogsPath, navigate, usePath } from './router'

function App() {
  const path = usePath()
  const fileId = matchLogsPath(path)
  const onAccuracy = matchAccuracyPath(path)

  return (
    <>
      <header className="topbar">
        <div className="container topbar-inner">
          <nav className="topbar-nav" aria-label="Main">
            <a
              className="wordmark"
              href="/"
              onClick={(event) => {
                event.preventDefault()
                navigate('/')
              }}
            >
              LogWhisperer
            </a>
            <a
              className="topbar-link"
              href={accuracyPath()}
              aria-current={onAccuracy ? 'page' : undefined}
              onClick={(event) => {
                event.preventDefault()
                navigate(accuracyPath())
              }}
            >
              Accuracy
            </a>
          </nav>
          <BackendStatus />
        </div>
      </header>

      <main className="container page">
        {onAccuracy ? <AccuracyPage /> : fileId ? <LogsPage key={fileId} fileId={fileId} /> : <UploadPage />}
      </main>
    </>
  )
}

export default App
