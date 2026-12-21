"""One JSON sample per contract, with every field present."""

from typing import Any

Json = dict[str, Any]

TIME = "2026-01-01T00:00:00Z"
RUN = {"run_id": "run-1"}
SEG = {"segment_id": "seg-001"}
SENTENCE = "A planet falls around the sun without ever landing on it."

provenance: Json = {
    "role": "reviewer",
    "model_id": "org/model",
    "model_version": "abc123",
    "temperature": 0.1,
    "prompt_version": "reviewer.r1.v1",
    "input_hash": "0" * 64,
    "output_tokens": 10,
    "latency_ms": 5,
}
PROV = {"provenance": provenance}

concept_request: Json = {
    "concept": "gravitational slingshot",
    "depth": 1,
    "time_s": 120,
    "cover_nearby": False,
    "prompt": "use sport examples",
    "language": "en",
    "learner_id": None,
}
answer_item: Json = {"field": "angle", "value": "energy", "source": "student"}
answers: Json = {**RUN, "answers": [answer_item]}

sense: Json = {
    "sense_id": "momentum-physics",
    "label": "physics",
    "definition": "Mass times velocity.",
    "domains": ["mechanics"],
}
glossary_entry: Json = {
    "term_id": "momentum",
    "label": "Momentum",
    "domain": "mechanics",
    "senses": [sense],
    "aliases": ["linear momentum"],
}
glossary_match: Json = {"term_id": "momentum", "senses": [sense]}
term_list_item: Json = {
    "term_id": "momentum",
    "label": "Momentum",
    "gloss": "How hard something is to stop.",
    "audio_url": None,
    **SEG,
}

graph_link: Json = {"concept_id": "gravity", "title": "Gravity", "relation": "requires"}
concept_graph: Json = {"concept_id": "orbit", "prerequisites": [graph_link], "follow_ups": []}
graph_neighbor: Json = {
    "concept_id": "gravity",
    "title": "Gravity",
    "one_line_summary": "Mass attracts mass.",
    "relation": "requires",
}

intuition_map: Json = {
    "problem": SENTENCE,
    "analogy": SENTENCE,
    "building_blocks": ["falling", "sideways speed"],
    "analogy_breaks": SENTENCE,
}
equation: Json = {"latex": r"p = m v"}
visual_spec: Json = {"kind": "mermaid", "spec": "graph TD; A-->B", "alt_text": "A leads to B"}
animation_spec: Json = {"kind": "simulation", "intent": "an orbit", "claims_shown": ["it loops"]}
segment: Json = {
    **SEG,
    "narration": SENTENCE,
    "word_count": 11,
    "terms_introduced": ["momentum"],
    "equation": equation,
    "visual": visual_spec,
    "animation": animation_spec,
}
candidate_sense: Json = {"label": "physics", "definition": "Mass times velocity."}
ask_followup: Json = {
    "term": "momentum",
    "candidate_senses": [candidate_sense, {"label": "sport", "definition": "A winning run."}],
    "default_sense": "physics",
    "scope": "term",
    **SEG,
}

sim_param: Json = {
    "name": "speed",
    "label": "Speed",
    "min": 0.0,
    "max": 2.0,
    "default": 1.0,
    "step": 0.1,
}
sim_failure: Json = {"stage": "runtime", "message": "NaN in series x", "line": 12}
invariant_spec: Json = {
    "name": "energy",
    "series": "energy",
    "rule": "max_abs_drift_pct",
    "limit": 1.0,
    "min": None,
    "max": None,
}
expected_value: Json = {"series": "x", "at_t": 1.0, "value": 2.0, "tolerance": 0.1}
reference_case: Json = {"params": {"speed": 1.0}, "expected": [expected_value]}
sim_spec: Json = {
    "sim_id": "run-1:seg-001",
    "html": "<!doctype html>" + "x" * 200,
    "controls": [sim_param],
    "playback_api": ["play", "pause", "seek", "setParam", "getTrace", "reset"],
    "claims_shown": ["it loops"],
    "invariants": [invariant_spec],
    "reference_case": reference_case,
    "static_frame_t": 0.0,
    **PROV,
}
series_summary: Json = {"name": "x", "min": 0.0, "max": 1.0, "final": 0.5, "drift_pct": 0.1}
invariant_result: Json = {"name": "energy", "passed": True, "detail": None}
sandbox_report: Json = {
    "sim_id": "run-1:seg-001",
    "attempt": 1,
    "static_scan_ok": True,
    "runtime_ok": True,
    "runtime_errors": [],
    "series": [series_summary],
    "invariant_results": [invariant_result],
    "reference_ok": True,
    "reference_detail": None,
    "duration_ms": 900,
    "failure": None,
}
claim_verdict: Json = {"claim": "it loops", "verdict": "supported", "detail": None}
sim_claims_result: Json = {
    "sim_id": "run-1:seg-001",
    "verdicts": [claim_verdict],
    "overall": "pass",
    **PROV,
}

equation_item: Json = {**SEG, "latex": r"\frac{a}{b}"}
restatement: Json = {**SEG, "restatement": "Momentum is mass times velocity."}
narration_item: Json = {**SEG, "narration": SENTENCE}
comparator_input: Json = {
    **SEG,
    "restatement": "Momentum is mass times velocity.",
    "narration_excerpt": SENTENCE,
}
comparator_verdict: Json = {
    **SEG,
    "verdict": "mismatch",
    "mismatch_kind": ["direction"],
    "detail": "The narration inverts the relationship.",
}
review_issue: Json = {
    **SEG,
    "issue_type": "inaccurate",
    "explanation": "Orbits are not circular in general.",
    "suggested_fix": None,
    "severity": "blocking",
}
evidence_item: Json = {
    "url": "https://example.org",
    "claim_checked": "Orbits are ellipses.",
    "supports": True,
}
segment_feedback: Json = {
    **SEG,
    "attempt": 1,
    "issues": [review_issue],
    "mismatches": [comparator_verdict],
}
review_phase1_input: Json = {**RUN, "equations": [equation_item]}
review_phase2_input: Json = {
    **RUN,
    "domain": "mechanics",
    "depth_target": 1,
    "fact_sensitive": False,
    "intuition_map": intuition_map,
    "narration_segments": [narration_item],
    "equation_checks": [comparator_input],
    "glossary_context": [glossary_entry],
}

question_option: Json = {"value": "energy", "label": "Energy"}
architect_question: Json = {
    "field": "angle",
    "prompt_text": "Which angle?",
    "options": [question_option, {"value": "forces", "label": "Forces"}],
    "default": "energy",
}
skipped_reason: Json = {"field": "math_level", "reason": "not_changing_story"}
resolved_sense: Json = {"term_id": "momentum", "sense_id": "momentum-physics"}
sanitizer_flag: Json = {"reason": "role_marker", "action": "dropped"}

boundary: Json = {**SEG, "start_s": 0.0, "end_s": 4.5}
word_timing: Json = {**SEG, "text": "planet", "start_s": 0.2, "end_s": 0.6}
visual_result: Json = {
    **RUN,
    **SEG,
    "kind": "scene",
    "image_uri": "s3://bucket/a.png",
    "mermaid_source": None,
    "mermaid_ok": None,
    "alt_text": "A planet",
    "width": 1280,
    "height": 720,
    **PROV,
}
sim_package_ref: Json = {
    "sim_id": "run-1:seg-001",
    "status": "passed",
    "object_uri": "s3://bucket/sim.html",
    "fallback_visual_uri": None,
    "controls": [sim_param],
    "playback_api": ["play"],
    "static_frame_t": 0.0,
}
package_segment: Json = {
    **SEG,
    "title": None,
    "narration": SENTENCE,
    "start_s": 0.0,
    "end_s": 4.5,
    "words": [word_timing],
    "terms_introduced": ["momentum"],
    "equation": equation,
    "visual": visual_result,
    "sim": sim_package_ref,
    "status": "passed",
    "reviewer_summary": None,
}
package_provenance: Json = {
    **RUN,
    "prompt_version": "storyteller.user.v1",
    "models": [{"role": "story", "model_id": "org/model", "model_version": "abc123"}],
    "family_check": {"story": "deepseek", "maker": "qwen", "review": "mistral"},
    "verdicts": [{"segment_id": "seg-001", "verdict": "pass"}],
    "answers": answers,
    "created_at": TIME,
}
api_error_body: Json = {
    "code": "rate_limited",
    "message": "Try again later.",
    "retry_after_s": 60,
    "field_errors": None,
}

SAMPLES: dict[str, Json] = {
    "Provenance": provenance,
    "ValidationIssue": {"code": "word_budget_exceeded", "severity": "error", **SEG, "message": "x"},
    "ConceptRequest": concept_request,
    "LearnerCreate": {"under_13": True},
    "RunCreated": {**RUN, "status": "queued", "events_url": "/e", "status_url": "/s"},
    "AnswerItem": answer_item,
    "Answers": answers,
    "GlossarySense": sense,
    "GlossaryEntry": glossary_entry,
    "GlossaryMatch": glossary_match,
    "TermRequest": {
        "term_id": "momentum",
        "label": "Momentum",
        "domain": "mechanics",
        "sense": sense,
        "first_seen_depth": 1,
        "example_context": SENTENCE,
    },
    "TermEntry": {
        "term_id": "momentum",
        "sense_id": "momentum-physics",
        "gloss": "How hard something is to stop.",
        "definition_script": "word " * 70,
        "has_example": True,
        "has_contrast": True,
        **PROV,
        "audio_uri": None,
        "duration_s": None,
        "status": "draft",
    },
    "TermListItem": term_list_item,
    "GraphLink": graph_link,
    "ConceptGraph": concept_graph,
    "GraphNeighbor": graph_neighbor,
    "IntuitionMap": intuition_map,
    "Equation": equation,
    "VisualSpec": visual_spec,
    "AnimationSpec": animation_spec,
    "Segment": segment,
    "CandidateSense": candidate_sense,
    "AskFollowup": ask_followup,
    "StoryDraft": {
        **RUN,
        "depth": 1,
        "title": "Orbit",
        "summary": "Falling around.",
        "intuition_map": intuition_map,
        "segments": [{**segment, "segment_id": f"seg-00{n}"} for n in (1, 2, 3)],
        "tool_calls": [ask_followup],
        **PROV,
    },
    "SegmentPatch": {**RUN, "attempt": 2, "segments": [segment]},
    "SimParam": sim_param,
    "SimFailure": sim_failure,
    "SimRequest": {
        "sim_id": "run-1:seg-001",
        **SEG,
        "intent": "an orbit",
        "domain": "mechanics",
        "depth": 1,
        "duration_s": 20.0,
        "attempt": 2,
        "previous_failure": sim_failure,
        "narration_excerpt": SENTENCE,
    },
    "InvariantSpec": invariant_spec,
    "ExpectedValue": expected_value,
    "ReferenceCase": reference_case,
    "SimSpec": sim_spec,
    "SeriesSummary": series_summary,
    "InvariantResult": invariant_result,
    "SandboxReport": sandbox_report,
    "SimClaimsInput": {
        "sim_id": "run-1:seg-001",
        **SEG,
        "claims_shown": ["it loops"],
        "narration_excerpt": SENTENCE,
        "series": [series_summary],
        "invariant_results": [invariant_result],
    },
    "ClaimVerdict": claim_verdict,
    "SimClaimsResult": sim_claims_result,
    "SimArtifact": {
        "sim_id": "run-1:seg-001",
        **SEG,
        "status": "passed",
        "spec": sim_spec,
        "report": sandbox_report,
        "claims_result": sim_claims_result,
        "attempts": 1,
        "fallback_visual_uri": None,
        "object_uri": "s3://bucket/sim.html",
    },
    "EquationItem": equation_item,
    "ReviewPhase1Input": review_phase1_input,
    "Restatement": restatement,
    "ReviewPhase1Result": {**RUN, "restatements": [restatement], **PROV},
    "NarrationItem": narration_item,
    "EquationCheckItem": comparator_input,
    "ReviewPhase2Input": review_phase2_input,
    "ComparatorInput": comparator_input,
    "ComparatorVerdict": comparator_verdict,
    "ReviewIssue": review_issue,
    "EvidenceItem": evidence_item,
    "ReviewReport": {
        **RUN,
        "restatements": [restatement],
        "equation_verdicts": [comparator_verdict],
        "issues": [review_issue],
        "evidence": [evidence_item],
        "overall": "revise",
        "failed_segment_ids": ["seg-001"],
        **PROV,
    },
    "TermReviewInput": {
        "term_id": "momentum",
        "sense_label": "physics",
        "sense_definition": "Mass times velocity.",
        "example_sentence": SENTENCE,
        "definition_script": SENTENCE,
        "gloss": "How hard something is to stop.",
    },
    "TermReviewResult": {
        "term_id": "momentum",
        "verdict": "fail",
        "issues": [{**review_issue, "segment_id": "term:momentum"}],
        **PROV,
    },
    "SegmentFeedback": segment_feedback,
    "QuestionOption": question_option,
    "ArchitectQuestion": architect_question,
    "SkippedReason": skipped_reason,
    "ResolvedSense": resolved_sense,
    "ArchitectPhaseAInput": {
        **RUN,
        "concept": "orbit",
        "prompt": None,
        "glossary_matches": [glossary_match],
        "max_questions": 3,
    },
    "ArchitectPhaseAResult": {
        **PROV,
        "verdict": "term_ambiguous",
        "questions": [architect_question],
        "resolved_senses": [resolved_sense],
        "domain_hint": "mechanics",
        "skipped_reasons": [skipped_reason],
    },
    "ArchitectPhaseBInput": {
        **RUN,
        "request": concept_request,
        "answers": answers,
        "resolved_senses": [resolved_sense],
        "domain_hint": "mechanics",
        "glossary_entries": [glossary_entry],
        "graph_neighbors": [graph_neighbor],
        "feedback": [segment_feedback],
        "time_budget_s": {"1": 120, "2": 240, "3": 480},
        "word_targets": {"1": 266, "2": 532, "3": 1064},
    },
    "SanitizerFlag": sanitizer_flag,
    "StorytellerPrompt": {
        **RUN,
        "prompt_version": "storyteller.user.v1",
        "system_rules_ref": "storyteller.system.v1",
        "user_message": "CONCEPT: orbit",
        "preferences_clean": None,
        "sanitizer_flags": [sanitizer_flag],
        "glossary_context": [glossary_entry],
        "feedback_block": None,
        "prompt_text": "CONCEPT: orbit",
        "prompt_hash": "0" * 64,
    },
    "TtsSegmentInput": narration_item,
    "TtsRequest": {
        **RUN,
        "depth": 1,
        "voice_id": "af_heart",
        "sample_rate": 44100,
        "segments": [narration_item],
    },
    "SegmentBoundary": boundary,
    "TtsResult": {
        **RUN,
        "depth": 1,
        "audio_uri": "s3://bucket/a.mp3",
        "wav_uri": "s3://bucket/a.wav",
        "duration_s": 4.5,
        "boundaries": [boundary],
        **PROV,
    },
    "AlignInput": {
        **RUN,
        "depth": 1,
        "wav_uri": "s3://bucket/a.wav",
        "script": SENTENCE,
        "language": "en",
        "boundaries": [boundary],
    },
    "WordTiming": word_timing,
    "AlignResult": {
        **RUN,
        "depth": 1,
        "words": [word_timing],
        "mean_confidence": 0.9,
        "unmatched_tokens": 0,
        "segments_needing_resynthesis": [],
        **PROV,
    },
    "VisualRequest": {
        **RUN,
        **SEG,
        "kind": "scene",
        "spec": "a planet",
        "alt_text": "A planet",
        "style_profile": "app-default",
    },
    "VisualResult": visual_result,
    "SimPackageRef": sim_package_ref,
    "PackageSegment": package_segment,
    "PackageProvenance": package_provenance,
    "ConceptPackage": {
        "concept_id": "orbit",
        "version": "1.0.0",
        "depth": 1,
        "title": "Orbit",
        "summary": "Falling around.",
        "duration_s": 120.0,
        "audio_url": "/a.wav",
        "audio_mp3_url": "/a.mp3",
        "segments": [package_segment],
        "intuition_map": intuition_map,
        "terms": [term_list_item],
        "graph_links": concept_graph,
        "status": "completed",
        "provenance": package_provenance,
    },
    "RunEvent": {
        **RUN,
        "seq": 1,
        "type": "run.status",
        "payload": {"phase": "created"},
        "created_at": TIME,
    },
    "ProgressUpdate": {
        "concept_id": "orbit",
        "depth": 1,
        "position_s": 3.0,
        "completed": False,
        "terms_reviewed": ["momentum"],
    },
    "ApiErrorBody": api_error_body,
    "ApiError": {"error": api_error_body},
    "RunStatus": {
        **RUN,
        "concept_id": None,
        "status": "running",
        "phase": "storytelling",
        "progress": 0.3,
        "available_depths": [1],
        "waiting_for": None,
        "error": None,
        "updated_at": TIME,
    },
    "ConceptSummary": {
        "concept_id": "orbit",
        "title": "Orbit",
        "summary": "Falling around.",
        "domain": "mechanics",
        "available_depths": [1],
        "default_depth": 1,
        "duration_by_depth": {"1": 120.0},
        "status": "published",
        "updated_at": TIME,
    },
}
