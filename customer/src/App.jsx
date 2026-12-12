import { useState } from 'react'
import Home from './components/Home.jsx'
import FileClaim from './components/FileClaim.jsx'
import TrackClaim from './components/TrackClaim.jsx'

export default function App() {
  const [policy, setPolicy] = useState(null)
  const [view, setView] = useState('home') // home | file | track
  const [claimId, setClaimId] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  const goHome = () => { setView('home'); setRefreshKey((k) => k + 1) }
  const openClaim = (id) => { setClaimId(id); setView('track') }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand" onClick={goHome}>
          <div className="brand-mark">Claim<span>Desk</span></div>
          <div className="brand-sub">by SureDrive</div>
        </div>
        {policy && (
          <div className="topbar-policy">
            {policy.holder_first_name} · {policy.policy_no}
          </div>
        )}
      </header>

      {view === 'home' && (
        <Home
          policy={policy}
          setPolicy={setPolicy}
          onFile={() => setView('file')}
          onTrack={openClaim}
          onResetPolicy={() => setPolicy(null)}
        />
      )}

      {view === 'file' && (
        <FileClaim
          policy={policy}
          onDone={(id) => { openClaim(id); setRefreshKey((k) => k + 1) }}
          onCancel={goHome}
        />
      )}

      {view === 'track' && (
        <TrackClaim claimId={claimId} onBack={goHome} refreshKey={refreshKey} />
      )}
    </div>
  )
}
