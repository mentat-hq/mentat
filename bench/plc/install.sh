#!/bin/sh
# RuSTy (the free Structured Text compiler `plc`) and its standard library with a clock that a test can set, on a bare Ubuntu 24.04.
# RuSTy gives out no Linux build with that clock, so it's built from source: about 10 minutes on 4 cores, 6 GB of disk.
#     bench/plc/install.sh DIR        # DIR/plc, DIR/lib/libiec61131std.a, DIR/include/*.st
set -eu
to=$1 tag=v1.0.9 commit=865e3913d37
[ -x "$to/plc" ] && [ -f "$to/done" ] && exit 0
mkdir -p "$to" && cd "$to"
command -v cc >/dev/null && command -v bzip2 >/dev/null || { apt-get update -qq; apt-get install -y -qq build-essential bzip2 git curl ca-certificates >/dev/null; }  # a bare machine
export CARGO_HOME="$to/cargo" RUSTUP_HOME="$to/rustup" MAMBA_ROOT_PREFIX="$to/mamba" CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_DEBUG=0 CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
# LLVM 21 isn't in Ubuntu 24.04
[ -x mm/bin/micromamba ] || { mkdir -p mm; curl -fsSL --retry 5 https://conda.anaconda.org/conda-forge/linux-64/micromamba-2.10.0-1.tar.bz2 | tar xj -C mm bin/micromamba; }
[ -x llvm/bin/llvm-config ] || mm/bin/micromamba create -y -q -p "$to/llvm" --override-channels -c conda-forge llvmdev=21.1.8 llvm=21.1.8 zstd libxml2-devel zlib libffi
curl -fsSL --retry 5 https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init -o rustup-init
chmod +x rustup-init && ./rustup-init -y -q --no-modify-path --profile minimal --default-toolchain 1.100.1
[ -d src ] || git clone -q --depth 1 --branch "$tag" https://github.com/PLC-lang/rusty src
cd src
case $(git rev-parse HEAD) in "$commit"*) ;; *) echo "$tag isn't the commit it was"; exit 1 ;; esac
export LLVM_SYS_211_PREFIX="$to/llvm" PATH="$to/llvm/bin:$CARGO_HOME/bin:$PATH" RUSTFLAGS="-L $to/llvm/lib -C link-arg=-Wl,-rpath,$to/llvm/lib"
cargo build -q --release --bin plc
cargo build -q --release -p iec61131std --features mock_time
mkdir -p "$to/lib" "$to/include"
cp target/release/plc "$to/plc" && cp target/release/libiec61131std.a "$to/lib/" && cp libs/stdlib/iec61131-st/*.st "$to/include/"
cd "$to" && ./plc --version && rm -rf src cargo rustup mamba mm rustup-init && touch done
