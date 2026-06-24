# Bulk RNA-seq Analysis Standards

## Overview
Institutional best practices for bulk RNA-seq differential expression analysis.
Follow these defaults unless the user explicitly overrides them, so results are
comparable across studies and runs are reproducible.

## Metadata
**Authors**: Computational Biology team
**Affiliation**: (institutional — edit for your org)
**Short Description**: QC thresholds, normalization, and DE defaults for bulk RNA-seq.
**License**: Internal use
**Commercial Use**: Yes

## Guidance

### Quality control
- Drop samples with < 10M assigned reads or a median gene-body coverage skew.
- Remove genes with < 10 counts across all samples before modeling.
- Always inspect a PCA / sample-distance heatmap for batch effects and outliers
  before differential testing. Report any sample you exclude and why.

### Normalization & differential expression
- Default tool: pydeseq2 (DESeq2 model) for count data.
- Significance: adjusted p-value (Benjamini-Hochberg) < 0.05 AND |log2FC| >= 1.
- When known batches exist, include batch as a covariate in the design formula
  rather than correcting counts upfront.

### Reporting
- Always produce: a volcano plot, an MA plot, and a ranked DE-gene table (CSV)
  with log2FC, p-value, and adjusted p-value.
- State the design formula, the contrast, and the exact thresholds used in the
  written summary so the analysis is reproducible.
