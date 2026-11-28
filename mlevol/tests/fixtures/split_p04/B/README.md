---
dataset_info:
  features:
  - name: text
    dtype: string
  - name: label
    dtype: string
  splits:
  - name: train
    num_bytes: 1100
    num_examples: 11
  download_size: 550
  dataset_size: 1100
configs:
- config_name: default
  data_files:
  - split: train
    path: data/train-*
---

# Tiny classification set

Short texts with a label.
