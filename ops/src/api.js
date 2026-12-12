async function req(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    cache: 'no-store',
    ...options,
  })
  if (!res.ok) {
    let detail = `${res.status}`
    try {
      const body = await res.json()
      detail = body.detail || JSON.stringify(body)
    } catch { /* keep status */ }
    throw new Error(detail)
  }
  return res.json()
}

export const api = {
  claims: (params = {}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString()
    return req(`/api/claims${q ? '?' + q : ''}`)
  },
  claim: (id) => req(`/api/claims/${encodeURIComponent(id)}`),
  changeStatus: (id, body) =>
    req(`/api/claims/${encodeURIComponent(id)}/status`, { method: 'POST', body: JSON.stringify(body) }),
  addDocuments: (id, documents) =>
    req(`/api/claims/${encodeURIComponent(id)}/documents`, { method: 'POST', body: JSON.stringify({ documents }) }),
  runSla: (now) => req('/api/admin/run-sla', { method: 'POST', body: JSON.stringify({ now }) }),
  reset: () => req('/api/admin/reset', { method: 'POST', body: '{}' }),
}
