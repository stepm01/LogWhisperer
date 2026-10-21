import BackendStatus from './components/BackendStatus'
import LogsPage from './pages/LogsPage'
import UploadPage from './pages/UploadPage'
import { matchLogsPath, navigate, usePath } from './router'

function App() {
  const path = usePath()
  const fileId = matchLogsPath(path)

  return (
    <>
      <header className="topbar">
        <div className="container topbar-inner">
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
          <BackendStatus />
        </div>
      </header>

      <main className="container page">
        {fileId ? <LogsPage key={fileId} fileId={fileId} /> : <UploadPage />}
      </main>
    </>
  )
}

export default App
