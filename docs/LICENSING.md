# Licensing

| Part | Licence | Reason |
|---|---|---|
| Our own code | Apache-2.0 ([LICENSE](../LICENSE)) | Our choice |
| `driver/` | GPL-2.0-only | It is a Linux kernel module |
| `virtax/patches/` | The licence of each file changed, mostly PolyForm Noncommercial 1.0.0 | They are changes to [Virtax](https://github.com/boxd-sh/virtax) |

Fetched and built by `scripts/build-shield.sh`, not stored here: [liboqs](https://github.com/open-quantum-safe/liboqs) and [oqs-provider](https://github.com/open-quantum-safe/oqs-provider), both MIT.

Built by `scripts/build-decoder.sh`, not stored here: NVIDIA's [cudaq-qec](https://github.com/NVIDIA/cudaq-qec) 0.9.1 and [cudaq-realtime](https://github.com/NVIDIA/cuda-quantum), both Apache-2.0, with NVIDIA's CUDA runtime under the CUDA licence.

Fetched by `scripts/fetch-chip-data.sh`, not stored here: Google Quantum AI's surface code recordings, [10.5281/zenodo.6804040](https://doi.org/10.5281/zenodo.6804040), CC BY 4.0. The counts in `results/chip-*` come from them.

Third-party tools keep their own licences and are listed here when added. We do not copy code from other hackathon entries. Related work is credited in the README.
