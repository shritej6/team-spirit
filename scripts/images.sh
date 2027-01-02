# Source this file: the images that our machines start from, by digest, since a tag
# can be given to another image. The tag says which one it is, for a reader.
# What apt and pip install on top of them is not fixed by this.
# check-code.py fails when an image in any script has no digest.
# shellcheck shell=bash disable=SC2034
BUSYBOX=docker.io/library/busybox:1.37@sha256:5b0da975d434fb4475a57a353c505122dffbe8b066b7414a3a4391e20bc41028
PYTHON_SLIM=docker.io/library/python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
UBUNTU=docker.io/library/ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
VALKEY=docker.io/valkey/valkey:9.2.2@sha256:4f4df4329a2987d49cc51196136f523cbba2f8bd331cca23a7d85ca058e2d28d
