# FlatBuffers runtime (vendored)

The C++ runtime headers that `include/flatbuffers/flatbuffers.h` pulls in, copied unchanged from
[google/flatbuffers](https://github.com/google/flatbuffers) tag `v24.3.25`
(commit `595bf0007ab1929570c7671f091313c8fc20644e`), under the Apache 2.0 licence in `LICENSE`.

The PlatformIO registry has no FlatBuffers package and the Conan remote (`sparetools-flatbuffers/24.3.25`)
is not reachable from CI, so the firmware build had no `flatbuffers/flatbuffers.h`. PlatformIO picks this
library up from `lib/` for every environment whose sources include the header.

To update: copy the same files from a newer tag and change the version in `library.json` and here.
