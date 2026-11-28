---
dataset_info:
  features:
  - name: text
    dtype: string
  - name: label
    dtype: string
  splits:
  - name: train
    num_bytes: 2400
    num_examples: 24
  - name: test
    num_bytes: 700
    num_examples: 7
  download_size: 1550
  dataset_size: 3100
configs:
- config_name: default
  data_files:
  - split: train
    path: data/train-*
  - split: test
    path: data/test-*
---

# Tiny classification set

Short texts with a label.
