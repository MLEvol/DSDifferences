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
  - name: validation
    num_bytes: 200
    num_examples: 2
  download_size: 600
  dataset_size: 1200
configs:
- config_name: default
  data_files:
  - split: train
    path: data/train-*
  - split: validation
    path: data/validation-*
---

# Tiny classification set

Short texts with a label.
