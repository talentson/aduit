# Audit System Comprehensive Upgrade Plan

## Overview

Three-phase upgrade covering: Knowledge Pipeline, Audit Rules Integration, and Qwen3:8B Fine-Tuning.

**Timeline**: 3 phases, ~12 weeks  
**Dependencies**: Phase 1 → Phase 2 (rules need KB to cross-reference), Phase 1 → Phase 3 (training data generation needs pipeline)

---

## Phase 1: Knowledge Pipeline Upgrade (Weeks 1-4)

### Problem
- `_clean_extracted_text` does minimal regex whitespace cleanup
- No entity extraction, no semantic dedup, no classification
- 3 overlapping KB implementations: SimpleKnowledgeBase, AuditKnowledgeBase, UnifiedKnowledgeBase
- Import/export exists but cleaning and classification are non-existent

### Goal
Unified `KnowledgePipeline` that orchestrates: Import → Clean → Extract → Classify → Dedup → Index → Export

### Architecture

```
KnowledgePipeline
├── Stage 1: Import (reuse KnowledgeImportExportManager)
├── Stage 2: Clean (enhanced text cleaning)
├── Stage 3: Extract (entities, tables, metadata)
├── Stage 4: Classify (audit domain categories)
├── Stage 5: Dedup (semantic similarity)
├── Stage 6: Index (UnifiedKnowledgeBase integration)
└── Stage 7: Export (existing formats)
```

### Deliverables

#### 1.1 `app/services/knowledge_pipeline.py` — New file
- `KnowledgePipeline` class with pluggable stages
- Each stage: `StageInput → StageOutput` interface
- `run_pipeline(input_files, config) → PipelineResult`
- Progress callbacks for each stage
- Error handling with stage-level rollback

#### 1.2 `app/services/pipeline_stages/cleaner.py` — New file
- `TextCleanerStage`: Normalize whitespace, remove control chars, fix encoding
- `TableCleanerStage`: Normalize column names, remove empty rows/cols, type inference
- `MetadataExtractorStage`: Extract dates, authors, document types, audit years

#### 1.3 `app/services/pipeline_stages/extractor.py` — New file
- `EntityExtractorStage`: Extract audit entities (金额, 日期, 部门, 项目, 合同号)
- `RegulationExtractorStage`: Extract regulation references (《XXX》第X条)
- `TableStructureStage`: Normalize table structures, infer column types

#### 1.4 `app/services/pipeline_stages/classifier.py` — New file
- `RuleBasedClassifier`: Match against existing audit categories + keywords
- `EmbeddingClassifier`: Use vector similarity to classify into existing categories
- Category confidence scoring

#### 1.5 `app/services/pipeline_stages/deduplicator.py` — New file
- `SemanticDeduplicator`: Vector similarity threshold (cosine > 0.95)
- `ExactDeduplicator`: Hash-based exact match
- Merge strategy for duplicates (keep newest, merge metadata)

#### 1.6 Consolidate KB implementations
- Deprecate `SimpleKnowledgeBase` → redirect to `UnifiedKnowledgeBase`
- Deprecate `AuditKnowledgeBase` → redirect to `UnifiedKnowledgeBase`
- Keep `KnowledgeBase` (base.py) as backward-compatible wrapper
- All new code uses `UnifiedKnowledgeBase` directly

### Verification
- [ ] Pipeline can ingest 100+ mixed-format files without errors
- [ ] Cleaned text has no control chars, normalized whitespace
- [ ] Entities extracted with >80% precision on test set
- [ ] Classification achieves >75% accuracy on existing labeled data
- [ ] Dedup removes >90% of exact duplicates

---

## Phase 2: Audit Rules Integration (Weeks 5-8)

### Problem
- 5 duplicate rules (E001-E005 duplicate R001-R005)
- Rules don't reference KB items (no cross-referencing)
- Performance tracking exists but no feedback loop
- No automated rule optimization

### Goal
Deduplicate rules, cross-link with KB, add feedback loop, automated optimization

### Deliverables

#### 2.1 Deduplicate rules
- Delete E001-E005 from `audit_rules.json`
- Merge their performance data into R001-R005
- Add validation to prevent future duplicates

#### 2.2 `app/services/rule_kb_bridge.py` — New file
- `RuleKBBridge`: Bidirectional linking between rules and KB items
- `link_rule_to_regulation(rule_id, regulation_id)`: Connect rules to regulations in KB
- `find_related_cases(rule_id)`: Search KB for cases matching rule patterns
- `suggest_new_rules(knowledge_items)`: Analyze KB items to suggest new rules
- Store links in `knowledge_index.json` as metadata

#### 2.3 Feedback loop in `AuditRulesManager`
- Add `apply_feedback(rule_id, is_true_positive, case_id)`: Update performance + link case
- Add `auto_disable_low_performance(threshold=0.3)`: Disable rules with low confidence
- Add `generate_optimization_report()`: Analyze patterns across all rules
- Add `suggest_keyword_expansion(rule_id)`: Analyze matched cases to suggest new keywords

#### 2.4 Rule optimization engine
- `app/services/rule_optimizer.py` — New file
- `RuleOptimizer`: Analyze rule performance patterns
- `expand_keywords(rule_id, matched_cases)`: Add high-frequency terms from matched cases
- `refine_patterns(rule_id, false_positive_cases)`: Adjust regex to reduce false positives
- `merge_similar_rules(rule_ids)`: Suggest merging rules with >80% overlap
- `split_overly_broad_rules(rule_id)`: Suggest splitting rules matching too many categories

### Verification
- [ ] No duplicate rules in audit_rules.json
- [ ] Each R* rule has at least 1 regulation link to KB
- [ ] Performance feedback loop updates correctly
- [ ] Low-performance rules auto-disabled after threshold
- [ ] Optimization report generated with actionable suggestions

---

## Phase 3: Qwen3:8B Fine-Tuning (Weeks 9-12)

### Problem
- Fine-tuner targets Qwen2-7B, not Qwen3:8B
- Training data: only 87 samples (too small)
- No integration with uploaded files for training data generation
- No PDF ingestion for AuditWen paper

### Goal
Migrate to Qwen3:8B, expand training data from KB, integrate with pipeline

### Deliverables

#### 3.1 Model migration
- Update `ModelSize` enum: add `QWEN3_8B = "Qwen/Qwen3-8B"`
- Update `TrainingConfig` defaults for Qwen3 architecture
  - Tokenizer: Qwen3 uses different tokenizer (check HuggingFace)
  - LoRA target modules: may differ (q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj)
  - Max seq length: Qwen3 supports 32K context
- Test loading Qwen3-8B with existing LoRA config
- Update `create_fine_tuning_pipeline()` factory function

#### 3.2 Training data expansion
- `app/services/training_data_generator.py` — New file
- `TrainingDataGenerator`: Generate QA pairs from KB items
- `generate_qa_from_regulations(regulations)`: Create instruction-following pairs
- `generate_qa_from_cases(cases)`: Create case analysis pairs
- `generate_qa_from_rules(rules)`: Create rule matching pairs
- `generate_ner_samples(entities)`: Create NER training samples
- `generate_relation_samples(relations)`: Create relation extraction samples
- Target: 500+ samples minimum (current: 87)

#### 3.3 Pipeline integration
- Add `TrainingDataStage` to KnowledgePipeline
- Auto-generate training data from imported/processed documents
- Format: JSONL with instruction/input/output fields
- Quality filtering: remove low-quality samples, balance categories

#### 3.4 PDF ingestion for AuditWen
- Add `AuditWenPaperIngester`: Extract training data from AuditWen paper
- Use pdfplumber/PyPDF2 for text extraction
- Extract: methodologies, case studies, evaluation metrics
- Format as training samples for Qwen3

#### 3.5 Training configuration updates
- `LoRAConfig`: Adjust rank/alpha for 8B model (rank=128, alpha=32)
- `TrainingConfig`: Adjust batch size for 8B model (batch_size=4)
- `TrainingConfig`: Increase epochs to 20 for larger model
- Add QLoRA support (4-bit quantization for memory efficiency)

### Verification
- [ ] Qwen3-8B loads successfully with LoRA adapter
- [ ] Training data expanded to 500+ samples
- [ ] Training runs without OOM errors on 8B model
- [ ] Generated QA pairs pass human review (sample 50)
- [ ] Fine-tuned model passes evaluation metrics (accuracy, BERTScore, ROUGE-L)

---

## Dependency Graph

```
Phase 1 (Knowledge Pipeline)
    ├── 1.1 Pipeline core ──────────────────────────────┐
    ├── 1.2 Cleaner ────────────────────────────────────┤
    ├── 1.3 Extractor ──────────────────────────────────┤
    ├── 1.4 Classifier ─────────────────────────────────┤
    ├── 1.5 Deduplicator ───────────────────────────────┤
    └── 1.6 KB consolidation ───────────────────────────┘
                                                         │
                                                         ▼
Phase 2 (Audit Rules) ◄─────────────────────────────────┘
    ├── 2.1 Deduplicate ────────────────────────────────┐
    ├── 2.2 Rule-KB bridge ─────────────────────────────┤
    ├── 2.3 Feedback loop ──────────────────────────────┤
    └── 2.4 Rule optimizer ─────────────────────────────┘
                                                         │
                                                         ▼
Phase 3 (Qwen3 Fine-Tuning) ◄──────────────────────────┘
    ├── 3.1 Model migration ────────────────────────────┐
    ├── 3.2 Training data expansion ────────────────────┤
    ├── 3.3 Pipeline integration ───────────────────────┤
    ├── 3.4 PDF ingestion ──────────────────────────────┤
    └── 3.5 Training config ────────────────────────────┘
```

## Risk Mitigation

| Risk | Impact | Mitigation |
|------|--------|------------|
| Qwen3 tokenizer incompatibility | High | Test early, fallback to Qwen2 with expanded data |
| OOM on 8B model | High | QLoRA 4-bit quantization, gradient accumulation |
| Low-quality training data | Medium | Quality filtering, human review, balanced sampling |
| KB consolidation breaks existing code | Medium | Keep backward-compatible wrappers, gradual migration |
| Entity extraction precision low | Medium | Start with high-precision rules, expand gradually |

## Success Criteria

1. **Knowledge Pipeline**: Handles 100+ files, >80% entity extraction precision, >75% classification accuracy
2. **Audit Rules**: Zero duplicates, all rules linked to KB, performance feedback loop active
3. **Fine-Tuning**: Qwen3-8B trained on 500+ samples, evaluation metrics exceed baseline by 10%+

## File Structure After Upgrade

```
app/
├── services/
│   ├── knowledge_pipeline.py          # NEW - Pipeline orchestrator
│   ├── pipeline_stages/
│   │   ├── __init__.py
│   │   ├── cleaner.py                 # NEW - Text/table cleaning
│   │   ├── extractor.py               # NEW - Entity extraction
│   │   ├── classifier.py              # NEW - Category classification
│   │   ├── deduplicator.py            # NEW - Semantic dedup
│   │   └── training_data.py           # NEW - Training data generation
│   ├── rule_kb_bridge.py              # NEW - Rule-KB integration
│   ├── rule_optimizer.py              # NEW - Rule optimization
│   ├── training_data_generator.py     # NEW - Training data from KB
│   ├── unified_knowledge_base.py      # EXISTING - Primary KB service
│   ├── audit_rules_manager.py         # MODIFIED - Add feedback loop
│   └── knowledge_import_export.py     # EXISTING - Import/export
├── deep_learning/
│   └── audit_fine_tuner.py            # MODIFIED - Qwen3 support
└── data/
    ├── audit_rules.json               # MODIFIED - Deduplicated
    └── knowledge_index.json           # MODIFIED - Rule links added
```

---

*Generated: 2026-03-30*
*Plan ID: audit-system-upgrade-v1*
