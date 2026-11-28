---
dataset_info:
  features:
  - name: text
    dtype: string
  - name: label
    dtype: string
  splits:
  - name: train
    num_bytes: 1000
    num_examples: 10
  download_size: 500
  dataset_size: 1000
configs:
- config_name: default
  data_files:
  - split: train
    path: data/train-*
---

# Tiny classification set

Short texts with a label.
