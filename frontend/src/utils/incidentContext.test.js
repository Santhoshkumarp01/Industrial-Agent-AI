import test from 'node:test'
import assert from 'node:assert/strict'
import { incidentContext, stageDisplayDelay } from './incidentContext.js'

test('follow-up context retains captured equipment and only received findings', () => {
  const incident = { machineName: 'Motor A', isDemo: true, capturedAt: '2026-12-27T10:00:00Z', description: 'Vibration event', readings: { vibration_mm_s: 9.4 } }
  const context = JSON.parse(incidentContext(incident, [
    { type: 'progress', agent: 'risk', data: null },
    { type: 'agent_complete', agent: 'root_cause', data: { root_cause: 'Suspected misalignment' } },
  ]))
  assert.equal(context.source, 'simulated anomaly')
  assert.equal(context.readings.vibration_mm_s, 9.4)
  assert.equal(context.findings.length, 1)
  assert.equal(context.findings[0].data.root_cause, 'Suspected misalignment')
  assert.equal(incidentContext(null), '')
})

test('presentation pacing only delays rapid received stages', () => {
  assert.equal(stageDisplayDelay(100, 100), 1100)
  assert.equal(stageDisplayDelay(100, 600), 600)
  assert.equal(stageDisplayDelay(100, 2000), 0)
})
