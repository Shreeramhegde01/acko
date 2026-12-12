const base = ''

async function req(path, options = {}) {
  const res = await fetch(base + path, {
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
  findPolicy: (policyNo, regNo) => {
    const qs = new URLSearchParams()
    if (policyNo) qs.set('policy_no', policyNo)
    if (regNo) qs.set('reg_no', regNo)
    return req(`/api/policies?${qs.toString()}`)
  },
  garages: () => req('/api/garages'),
  claimsForPolicy: (policyNo) => req(`/api/claims?policy_no=${encodeURIComponent(policyNo)}`),
  claim: (id) => req(`/api/claims/${encodeURIComponent(id)}`),
  fileClaim: (claim) => req('/api/claims', { method: 'POST', body: JSON.stringify(claim) }),
  addDocuments: (id, documents) =>
    req(`/api/claims/${encodeURIComponent(id)}/documents`, { method: 'POST', body: JSON.stringify({ documents }) }),
  uploadPhotos: async (id, files) => {
    const fd = new FormData()
    for (const f of files) fd.append('files', f, f.name)
    const res = await fetch(`/api/claims/${encodeURIComponent(id)}/photos`, { method: 'POST', body: fd })
    if (!res.ok) throw new Error(`photo upload failed (${res.status})`)
    return res.json()
  },
  uploadDocument: async (id, docType, files) => {
    const fd = new FormData()
    fd.append('doc_type', docType)
    for (const f of files) fd.append('files', f, f.name)
    const res = await fetch(`/api/claims/${encodeURIComponent(id)}/document-files`, { method: 'POST', body: fd })
    if (!res.ok) throw new Error(`document upload failed (${res.status})`)
    return res.json()
  },
  ncbDecision: (id, proceed) =>
    req(`/api/claims/${encodeURIComponent(id)}/ncb-decision`, { method: 'POST', body: JSON.stringify({ proceed }) }),
}
