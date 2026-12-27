"""Offline regressions for chat grounding, context ordering, and API quotas.

Heavy inference and storage adapters are replaced; production answerer, schemas,
citation mapping, query rewriting, and Gemini retry code execute normally.
"""
import importlib.util
import logging
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from models.schemas import RetrievedChunk

ROOT = Path(__file__).resolve().parents[1]


def load(name, file, replacements):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, replacements):
        spec.loader.exec_module(module)
    return module


def adapter(**attrs):
    module = ModuleType('test_adapter')
    module.__dict__.update(attrs)
    return module


def chunk(heading, text, score=0.9, parent=None):
    return RetrievedChunk(
        chunk_id=heading, doc_id='motor', doc_name='AC Drive Motor.pdf',
        equipment_tag='ac-drive-motor', block_type='paragraph', text=text,
        page_number=21, bbox=(0, 0, 1, 1), section_heading=heading,
        relevance_score=score, citation_ref='[C9]', parent_id=parent,
    )


def answerer():
    return load('regression_answerer', 'llm/answerer.py', {
        'llm.local_llm': adapter(generate=Mock(return_value='IEC/EN 60034-1 [C1]')),
    })


def test_regulations_not_replaced_by_contents_or_history():
    mod = answerer()
    toc = chunk('Table of contents', '\n'.join(f'{i}. Topic' for i in range(60)), 0.99)
    regulations = chunk('2.5.4 Regulations', 'Dimensions: IEC/EN 60034-1')
    result, _ = mod.generate_answer(
        'Which regulations does the AC drive motor comply with?', [toc, regulations],
        history_context='Engineer: What are the maintenance steps?',
    )
    prompt = mod.llm_generate.call_args.kwargs['user_prompt']
    assert 'CRITICAL SECTION LOCK' not in prompt
    assert 'Table of contents' not in prompt
    assert result.citations[0].section_heading == '2.5.4 Regulations'
    assert result.citations[0].ref == '[C1]'


def test_general_troubleshooting_keeps_multiple_sections():
    mod = answerer()
    _, used = mod._build_context_message(
        'What are the recommended maintenance steps for overheating and vibration?',
        [chunk('Cooling', 'Inspect cooling passages.'), chunk('Vibration', 'Check alignment.')],
    )
    assert [c.section_heading for c in used] == ['Cooling', 'Vibration']
    assert [c.citation_ref for c in used] == ['[C1]', '[C2]']


def test_numbered_safety_list_uses_matching_section_not_contents():
    mod = answerer()
    toc = chunk('Table of contents', '\n'.join(f'{i}. Topic' for i in range(60)))
    rules = chunk('Observing the five safety rules', '1. Isolate\n2. Protect\n3. Verify')
    _, used = mod._build_context_message('What are the five safety rules?', [toc, rules])
    assert len(used) == 1
    assert used[0].section_heading == rules.section_heading


def test_context_budget_and_honest_refusal():
    mod = answerer()
    chunks = [chunk(f'Section {i}', 'x' * 3500) for i in range(8)]
    prompt, used = mod._build_context_message('Explain the motor specifications', chunks)
    assert len(prompt) < 11000
    assert len(used) < len(chunks)
    refusal = 'This information could not be confirmed from the retrieved manual sections.'
    mod.llm_generate.return_value = refusal
    result, _ = mod.generate_answer('What is the motor speed?', chunks)
    assert result.answer == refusal
    assert 'Please ask a more specific question' not in result.answer


def test_generation_failure_is_not_reported_as_loading():
    mod = answerer()
    mod.llm_generate.side_effect = RuntimeError('429 quota exhausted')
    result, metadata = mod.generate_answer('Which regulations?', [chunk('Regulations', 'IEC')])
    assert 'rate limited' in result.answer
    assert 'loading' not in result.answer
    assert metadata['generation_failed']


def test_parent_order_and_confidence_follow_children():
    store = adapter(get_parent_sections=Mock(return_value={
        'low': {'full_text': 'Low match', 'section_heading': 'Contents'},
        'high': {'full_text': 'High match', 'section_heading': 'Regulations'},
    }))
    mod = load('regression_retriever', 'retrieval/retriever.py', {
        'embeddings.embedder': adapter(encode_query=Mock()),
        'vectorstore': adapter(qdrant_store=store),
        'retrieval.reranker': adapter(rerank=Mock()),
    })
    parents = mod._fetch_parent_sections([
        chunk('Regulations', 'IEC', 0.97, 'high'),
        chunk('Contents', 'Index', 0.4, 'low'),
    ])
    assert [c.chunk_id for c in parents] == ['high', 'low']
    assert [c.relevance_score for c in parents] == [0.97, 0.4]


def test_exact_manual_question_does_not_expand_to_motor_faults():
    mod = load('regression_rewriter', 'retrieval/query_rewriter.py', {})
    question = 'Which regulations does the AC drive motor comply with in the manual?'
    assert mod.rewrite_query(question) == [question]


def test_gemini_respects_server_retry_delay():
    mod = load('regression_llm', 'llm/local_llm.py', {})
    generate = Mock(side_effect=[RuntimeError('429 Please retry in 40.1s.'), SimpleNamespace(text='Answer')])
    google = adapter()
    api = adapter(configure=Mock(), GenerativeModel=Mock(return_value=SimpleNamespace(generate_content=generate)))
    google.generativeai = api
    with patch.dict(sys.modules, {'google': google, 'google.generativeai': api}), patch('time.sleep') as sleep:
        assert mod._generate_gemini('system', 'question', 800) == 'Answer'
        sleep.assert_called_once_with(41.1)
        assert generate.call_count == 2


def test_gemini_does_not_retry_invalid_credentials():
    mod = load('regression_llm', 'llm/local_llm.py', {})
    generate = Mock(side_effect=RuntimeError('403 invalid API key'))
    google = adapter()
    api = adapter(configure=Mock(), GenerativeModel=Mock(return_value=SimpleNamespace(generate_content=generate)))
    google.generativeai = api
    import pytest
    with patch.dict(sys.modules, {'google': google, 'google.generativeai': api}), patch('time.sleep') as sleep:
        with pytest.raises(RuntimeError, match='403'):
            mod._generate_gemini('system', 'question', 800)
        sleep.assert_not_called()
        assert generate.call_count == 1


def test_root_cause_heading_only_answer_is_not_blank():
    mod = load('regression_root_agent', 'agents/root_cause_agent.py', {
        'retrieval.retriever': adapter(retrieve=Mock()),
        'llm.local_llm': adapter(generate=Mock()),
    })
    assert mod._extract_root_cause('**Root cause:**\nBearing misalignment') == 'Bearing misalignment'
    assert mod._extract_root_cause('Root cause: Bearing wear') == 'Bearing wear'
    assert mod._extract_root_cause('')


def test_streaming_supplies_unit_labelled_sensor_values_to_diagnosis():
    diagnose = Mock(return_value={
        'root_cause': 'Misalignment', 'fault_description': 'High vibration',
        'confidence': 0.7, 'diagnosis_mode': 'ai_analysis',
    })
    mod = load('regression_stream', 'agents/streaming_orchestrator.py', {
        'agents.root_cause_agent': adapter(analyze_root_cause=diagnose),
        'agents.risk_agent': adapter(analyze_risk=Mock()),
        'agents.maintenance_agent': adapter(generate_maintenance_plan=Mock()),
    })
    mod._store_incident = Mock()
    events = mod.run_analysis_streaming('motor-a', 'Motor A', 'Vibration', {
        'vibration_mm_s': 9.4, 'bearing_temp_c': 85, 'motor_current_a': 0,
        'lube_pressure_bar': 3.2,
    }, 0.9, 'HIGH')
    next(events)
    next(events)
    completed = next(events)
    values = diagnose.call_args.kwargs['sensor_data']
    assert values['vibration'] == 9.4
    assert values['temperature'] == 85
    assert values['current'] == 0
    assert values['pressure'] == 3.2
    assert completed['data']['diagnosis_mode'] == 'ai_analysis'
    events.close()
