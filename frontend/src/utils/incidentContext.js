export function incidentContext(incident, updates = []) {
  if (!incident) return ''
  const completed = updates.filter((update) => update.type === 'agent_complete')
  return JSON.stringify({
    equipment: incident.machineName,
    source: incident.isDemo ? 'simulated anomaly' : 'monitored event',
    captured_at: incident.capturedAt,
    event: incident.description,
    readings: incident.readings,
    findings: completed.map(({ agent, data }) => ({ agent, data })),
  })
}

export function stageDisplayDelay(previousTime, now, minimumMs = 1100) {
  return Math.max(0, minimumMs - (now - previousTime))
}
