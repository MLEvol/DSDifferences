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
  - name: test
    num_bytes: 300
    num_examples: 3
  download_size: 650
  dataset_size: 1300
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
