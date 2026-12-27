import React, { useState } from 'react'

const STAGES = [
  { id: 'root_cause', label: 'Diagnose', title: 'Root cause analysis', input: 'Sensor snapshot + equipment manual', output: 'Diagnosis informs the risk assessment' },
  { id: 'risk', label: 'Assess risk', title: 'Risk and urgency', input: 'Diagnosis + anomaly severity', output: 'Risk and parts inform the maintenance plan' },
  { id: 'maintenance', label: 'Plan action', title: 'Maintenance planning', input: 'Diagnosis + risk + parts', output: 'Actions are recorded in the incident report' },
]

function summary(stage, update) {
  const data = update?.data || {}
  if (!update) return 'Waiting for the previous stage'
  if (update.status !== 'complete') return update.message || 'Processing available evidence'
  if (stage === 'root_cause') return data.root_cause || 'Diagnosis unavailable. Review the evidence before proceeding.'
  if (stage === 'risk') return `${data.risk_level || 'Unclassified'} risk${data.urgency_hours != null ? ` · action window ${data.urgency_hours}h` : ''}`
  return `${data.immediate_actions?.length || 0} immediate actions · ${data.repair_steps?.length || 0} repair steps`
}

export default function AgentStreamingStatus({ updates = [], state = 'running', machineName, onDismiss, incident }) {
  const [expanded, setExpanded] = useState(null)
  const latest = (id) => updates.filter((event) => event.agent === id).at(-1)
  const completed = STAGES.filter((stage) => latest(stage.id)?.status === 'complete').length
  const error = updates.filter((event) => event.type === 'error').at(-1)
  return (
    <section className="analysis-workflow" aria-label="Incident analysis workflow">
      <header className="analysis-workflow-header">
        <div><div className="analysis-eyebrow">INCIDENT WORKSPACE</div><h3>{machineName || 'Equipment analysis'}</h3></div>
        <span className={`analysis-run-state ${state}`} role="status">{state === 'complete' ? 'Ready for review' : state === 'error' ? 'Interrupted' : `${completed} / 3 stages received`}</span>
        {state !== 'running' && <button className="analysis-small-button" onClick={onDismiss}>Dismiss</button>}
      </header>
      {incident && <div className="analysis-trigger"><strong>{incident.isDemo ? 'Simulated anomaly' : 'Monitored event'}</strong><span>{incident.description || 'Review the recorded sensor snapshot.'}</span><small>Snapshot captured {new Date(incident.capturedAt).toLocaleTimeString()}</small></div>}
      <div className="analysis-stage-path" aria-label="Analysis sequence">
        {STAGES.map((stage, index) => <React.Fragment key={stage.id}>
          {index > 0 && <span className="analysis-path-arrow" aria-hidden="true">→</span>}
          <span className={latest(stage.id)?.status === 'complete' ? 'done' : ''}>{index + 1}. {stage.label}</span>
        </React.Fragment>)}
      </div>
      <div className="analysis-timeline">
        {STAGES.map((stage, index) => {
          const update = latest(stage.id)
          const data = update?.data || {}
          const done = update?.status === 'complete'
          const active = update && !done && state === 'running'
          const open = expanded === stage.id
          return <article key={stage.id} className={`analysis-stage ${done ? 'done' : active ? 'active' : 'pending'}`}>
            <div className="analysis-stage-marker" aria-hidden="true">{done ? '✓' : index + 1}</div>
            <div className="analysis-stage-content">
              <div className="analysis-stage-heading"><h4>{stage.title}</h4><span>{done ? 'Received' : active ? 'Working' : 'Pending'}</span></div>
              <div className="analysis-stage-input">Input: {stage.input}</div>
              <p>{summary(stage.id, update)}</p>
              {done && stage.id === 'root_cause' && <div className="analysis-stage-input">{data.diagnosis_mode === 'rule_based_fallback' ? 'Rule-based fallback: the AI service did not complete this diagnosis.' : data.diagnosis_mode === 'ai_analysis' ? 'AI-generated hypothesis; verify against the manual evidence.' : 'Diagnosis source not reported by this backend version.'}</div>}
              {done && <>
                <div className="analysis-stage-handoff">↳ {stage.output}</div>
                <button className="analysis-detail-toggle" aria-expanded={open} onClick={() => setExpanded(open ? null : stage.id)}>{open ? 'Hide findings −' : 'Review findings +'}</button>
              </>}
              {done && open && <div className="analysis-findings">
                {stage.id === 'root_cause' && <><p>{data.fault_description}</p><strong>Manual evidence: {data.evidence?.length || 0} retrieved passages</strong>{data.evidence?.map((source, i) => <p key={i}>{source.doc_name || 'Manual'} · page {source.page_number || source.page || '?'} · {source.section_heading || source.section || ''}</p>)}</>}
                {stage.id === 'risk' && <><p>Action window: {data.urgency_hours ?? 'Unavailable'} hours</p><p>Estimated remaining useful life: {data.rul_hours != null ? `${data.rul_hours} hours` : 'Not available'}</p><strong>Parts</strong><ul>{(data.parts_required || []).map((part) => <li key={part}>{part} — {data.parts_stock?.[part] != null ? `${data.parts_stock[part]} in stock` : 'Stock not reported'}</li>)}</ul><small>Risk and life estimates support review; they are not a confirmed failure prediction.</small></>}
                {stage.id === 'maintenance' && <><strong>Immediate actions</strong><ol>{data.immediate_actions?.map((action, i) => <li key={i}>{action}</li>)}</ol><strong>Repair plan</strong><ol>{data.repair_steps?.map((step, i) => <li key={i}>{step}</li>)}</ol></>}
              </div>}
            </div>
          </article>
        })}
      </div>
      {error && <p role="alert" className="analysis-error">{error.message}</p>}
      <footer className="analysis-workflow-footer">{state === 'complete' ? 'Review the incident summary in the assistant, then inspect the cited manual before acting.' : 'Stages are displayed sequentially for readability. Display timing does not measure AI processing time.'}</footer>
    </section>
  )
}
