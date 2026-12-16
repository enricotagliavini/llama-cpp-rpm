# run the test suite at build time
%bcond_with check
# build the test binaries only when the test suite runs
%if %{with check}
%global build_test ON
%else
%global build_test OFF
%endif

# use dispatch, dl feature to dynamically pick backend.
#
# This is forced ON (below) — it is not a real build option. We %%global it rather
# than using %%bcond_with so the carry-over patch stays a single line instead of
# flipping a %%bcond on every sync. Splitting the GPU backends into separate
# top-level packages only works when this feature is on: it lets the optional GPU
# backend .so modules live in their own directory (a dedicated ggml backend dir)
# instead of being linked into the llama-server binary. Without it, every backend
# is linked into that one binary, so any backend .so missing at run time would
# leave an unresolved symbol and fail to link/run.
%global with_dl_backend 1
%if %{with dl_backend}
%global build_dl ON
%global ggml_backend_dir %{_libdir}/ggml
%else
%global build_dl OFF
%endif

%ifarch x86_64
%bcond_without rocm
%else
%bcond_with rocm
%endif
# Needs a maintainer
%bcond_without vulkan
# Primary GPU path on x86_64 (no ROCm there). Kept off by the toolchain gap;
# enabled with --with cuda or by shipping cuda-toolkit in the build root.
%bcond_without cuda

%if %{with rocm}
%global build_hip ON
# the ROCm toolchain breaks compilation of the CPU components, especially on the
# AVX-512 builds: clang gets stuck and never finishes. Disabled until Fedora 46,
# where it should be fixed.
#%%global toolchain rocm
# hipcc does not support some clang flags
#%%global build_cxxflags %%(echo %%{optflags} | sed -e 's/-fstack-protector-strong/-Xarch_host -fstack-protector-strong/' -e 's/-fcf-protection/-Xarch_host -fcf-protection/' -e 's/-mtls-dialect=gnu2//')
%else
%global build_hip OFF
%global toolchain gcc
%endif
# gfx1250 has a problem
# ggml/src/ggml-cuda/template-instances/../common.cuh:759:18: error:
#   instruction not supported on this GPU (gfx1250): v_dot2_f32_f16
#  759 |     asm volatile("v_dot2_f32_f16 %0, %1, %2, %0" : "+v"(acc) : "v"(v), "v"(u));
#
# need our own gpu list, without gfx1250
# gfx1170 and gfx1171 (RDNA4) are not a valid HIP build target on Fedora 44 with
# ROCm 7.1 (no matching hardware/driver support), so keeping them makes the AMD
# codegen fail. Revisit on Fedora 45 / Fedora 46 where they should build for sure.
# also dropping gfx9-generic because llama.cpp throws a build error in recent release
%global rocm_gpu_list "gfx942;gfx950;gfx10-1-generic;gfx1100;gfx1101;gfx1102;gfx1103;gfx1150;gfx1151;gfx1152;gfx1153;gfx1200;gfx1201"

%if %{with vulkan}
%global build_vulkan ON
%else
%global build_vulkan OFF
%endif

%if %{with cuda}
%global build_cuda ON
%else
%global build_cuda OFF
%endif

Name:           llama-cpp
Summary:        Port of Facebook's LLaMA model in C/C++


# Licensecheck reports
#
# *No copyright* The Unlicense
# ----------------------------
# common/base64.hpp
# common/stb_image.h
# These are public domain
#
# MIT License
# -----------
# LICENSE
# ...
# This is the main license

License:        MIT AND Apache-2.0 AND LicenseRef-Fedora-Public-Domain
Version:        b13373
Release:        %autorelease

URL:            https://github.com/ggml-org/llama.cpp
Source0:        %{url}/archive/%{version}.tar.gz#/llama.cpp-%{version}.tar.gz

# The Vulkan backend compiles the shaderc compiler (shaderc + glslang +
# SPIRV-Tools + SPIRV-Headers) from source through an internal CMake
# FetchContent step in ggml/src/ggml-vulkan/cmake/shaderc, which downloads those
# four tarballs at build time. fedpkg forbids network access in the build (and it
# is bad practice), so bundle the exact pinned sources here and lay them out as a
# Shaderc checkout with its third_party deps in %%prep, then point the build at it
# via -DGGML_VULKAN_SHADERC_SOURCE_DIR. The four commits match sources.json in the
# ggml source (the ggml build has no find_package path for these, so system
# packages cannot be used).
Source1:        https://codeload.github.com/google/shaderc/tar.gz/b64fd42c4a2a9d501c47aca5d3571f7673a5e9cc#/shaderc-b64fd42.tar.gz
Source2:        https://codeload.github.com/KhronosGroup/glslang/tar.gz/e1b562a8bed273a02f30b59b66a5d499793cede5#/glslang-e1b562a.tar.gz
Source3:        https://codeload.github.com/KhronosGroup/SPIRV-Tools/tar.gz/ef96ed763b43b59b33b31b362f09a02b729fa1c9#/spirv-tools-ef96ed7.tar.gz
Source4:        https://codeload.github.com/KhronosGroup/SPIRV-Headers/tar.gz/04fd3caa1e8267e4d95c806cad901181728e1006#/spirv-headers-04fd3ca.tar.gz

# aarch64 needs a maintainer
ExclusiveArch:  x86_64 aarch64

BuildRequires:  cmake
BuildRequires:  curl
BuildRequires:  git
BuildRequires:  wget
BuildRequires:  xxd
BuildRequires:  langpacks-en
# above are packages in .github/workflows/server.yml
BuildRequires:  libcurl-devel
BuildRequires:  gcc-c++

%if %{with check}
BuildRequires:  python3-devel
BuildRequires:  python3dist(jinja2)
BuildRequires:  python3dist(numpy)
BuildRequires:  python3dist(safetensors)
BuildRequires:  python3dist(torch)
BuildRequires:  python3dist(transformers)
%endif

%if %{with rocm}
BuildRequires:  hipblas-devel
BuildRequires:  rocblas-devel
BuildRequires:  rocm-comgr-devel
BuildRequires:  rocm-hip-devel
BuildRequires:  rocm-runtime-devel
BuildRequires:  rocm-rpm-macros
BuildRequires:  rocminfo
%endif

%if %{with vulkan}
BuildRequires:  glslc
BuildRequires:  spirv-headers-devel
BuildRequires:  vulkan-loader-devel
%endif
%if %{with cuda}
BuildRequires:  cuda-toolkit
%endif

Requires:       curl
Recommends:     numactl

%description
The main goal of llama.cpp is to run the LLaMA model using 4-bit
integer quantization on a MacBook

* Plain C/C++ implementation without dependencies
* Apple silicon first-class citizen - optimized via ARM NEON, Accelerate
  and Metal frameworks
* AVX, AVX2 and AVX512 support for x86 architectures
* Mixed F16 / F32 precision
* 2-bit, 3-bit, 4-bit, 5-bit, 6-bit and 8-bit integer quantization support
* CUDA, Metal and OpenCL GPU backend support

The original implementation of llama.cpp was hacked in an evening.
Since then, the project has improved significantly thanks to many
contributions. This project is mainly for educational purposes and
serves as the main playground for developing new features for the
ggml library.

# Optional GPU backend libraries are split into their own top-level
# subpackages (see the modularity plan in AGENTS.md). Each one installs its
# libggml-*.so module into the dynamically loaded backend directory and requires
# the base package at the exact same release, so a
# backend and its CLI tools can never be installed at diverging versions.
%if %{with cuda}
%package cuda
Summary:        CUDA backend for %{name}
Requires:       %{name}%{?_isa} = %{version}-%{release}
# CUDA runtime + cuBLAS + driver sonames. The ones actually NEEDED are also
# pulled in by the automatic dependency generator, but listing them here keeps
# the intent explicit so a missing libcuda.so.1 cannot slip through.
Requires:       libcublas.so.13()(64bit)
Requires:       libcudart.so.13()(64bit)
Requires:       libcuda.so.1()(64bit)

%description cuda
The CUDA GPU backend for the ggml library used by %{name}.
Provides %{_libdir}/ggml/libggml-cuda.so, which the CLI tools
load dynamically at runtime.
%endif

%if %{with vulkan}
%package vulkan
Summary:        Vulkan backend for %{name}
Requires:       %{name}%{?_isa} = %{version}-%{release}

%description vulkan
The Vulkan GPU backend for the ggml library used by %{name}.
Provides %{_libdir}/ggml/libggml-vulkan.so, which the CLI tools
load dynamically at runtime.
%endif

%if %{with rocm}
%package hip
Summary:        ROCm/HIP backend for %{name}
Requires:       %{name}%{?_isa} = %{version}-%{release}
Requires:       hipblas
Requires:       rocblas

%description hip
The ROCm/HIP GPU backend for the ggml library used by %{name}.
Provides %{_libdir}/ggml/libggml-hip.so, which the CLI tools
load dynamically at runtime.
%endif

%package devel
Summary:        Port of Facebook's LLaMA model in C/C++
Requires:       %{name}%{?_isa} = %{version}-%{release}

%description devel
The main goal of llama.cpp is to run the LLaMA model using 4-bit
integer quantization on a MacBook

* Plain C/C++ implementation without dependencies
* Apple silicon first-class citizen - optimized via ARM NEON, Accelerate
  and Metal frameworks
* AVX, AVX2 and AVX512 support for x86 architectures
* Mixed F16 / F32 precision
* 2-bit, 3-bit, 4-bit, 5-bit, 6-bit and 8-bit integer quantization support
* CUDA, Metal and OpenCL GPU backend support

The original implementation of llama.cpp was hacked in an evening.
Since then, the project has improved significantly thanks to many
contributions. This project is mainly for educational purposes and
serves as the main playground for developing new features for the
ggml library.

%prep
%autosetup -p1 -n llama.cpp-%{version}

# Bundle the shaderc compiler sources (Sources 1-4) as a local Shaderc checkout
# with its third_party deps, so the Vulkan backend's vk-shaderc ExternalProject
# builds shaderc from these local sources instead of the FetchContent download
# that fedpkg forbids. GGML_VULKAN_SHADERC_SOURCE_DIR (set in %%build) makes the
# build read them from here. Only needed for the Vulkan backend.
%if %{with vulkan}
mkdir -p thirdparty/shaderc-deps
# shaderc root
tar xzf %{SOURCE1} --strip-components=1 -C thirdparty/shaderc-deps
# The build checks for third_party/shaderc (the shaderc checkout itself); point
# it at the root with a relative symlink, as a synced checkout would.
ln -s .. thirdparty/shaderc-deps/third_party/shaderc
mkdir -p thirdparty/shaderc-deps/third_party/glslang
tar xzf %{SOURCE2} --strip-components=1 -C thirdparty/shaderc-deps/third_party/glslang
mkdir -p thirdparty/shaderc-deps/third_party/spirv-tools
tar xzf %{SOURCE3} --strip-components=1 -C thirdparty/shaderc-deps/third_party/spirv-tools
mkdir -p thirdparty/shaderc-deps/third_party/spirv-headers
tar xzf %{SOURCE4} --strip-components=1 -C thirdparty/shaderc-deps/third_party/spirv-headers
%endif

# gcc 15 include cstdint
sed -i '/#include <vector.*/a#include <cstdint>' src/llama-mmap.h
 
# prebuilt web ui
rm -rf ui/apps/chat/dist
# git cruft
find . -name '.gitignore' -exec rm -rf {} \;

# Some lib*-impl's do not have so versions, so make them static
sed -i -e 's@add_library(${TARGET} @add_library(${TARGET} STATIC @' tools/batched-bench/CMakeLists.txt
sed -i -e 's@add_library(${TARGET} @add_library(${TARGET} STATIC @' tools/llama-bench/CMakeLists.txt
sed -i -e 's@add_library(${TARGET} @add_library(${TARGET} STATIC @' tools/cli/CMakeLists.txt
sed -i -e 's@add_library(${TARGET} @add_library(${TARGET} STATIC @' tools/completion/CMakeLists.txt
sed -i -e 's@add_library(${TARGET} @add_library(${TARGET} STATIC @' tools/fit-params/CMakeLists.txt
sed -i -e 's@add_library(${TARGET} @add_library(${TARGET} STATIC @' tools/perplexity/CMakeLists.txt
sed -i -e 's@add_library(${TARGET} @add_library(${TARGET} STATIC @' tools/quantize/CMakeLists.txt
sed -i -e 's@add_library(${TARGET}@add_library(${TARGET} STATIC @' tools/server/CMakeLists.txt

%build

%if %{with rocm}
export HIPCC_COMPILE_FLAGS_APPEND="--offload-compress"
# Because the ROCm toolchain is broken, we drive hipcc only for the ROCm files
# (as upstream recommends) and let the normal compiler build the CPU components.
# We can reconsider this in Fedora 46, where it should be fixed.
hip_cflags="${HIPCC_COMPILE_FLAGS_APPEND} $(rpm --define 'toolchain rocm' --eval '%%{build_cxxflags}' | sed -e 's/-fstack-protector-strong/-Xarch_host -fstack-protector-strong/' -e 's/-fcf-protection/-Xarch_host -fcf-protection/' -e 's/-mtls-dialect=gnu2//')"
hip_ldflags="$(rpm --define 'toolchain rocm' --eval '%%{build_ldflags}')"
export HIPCXX="$(hipconfig -l)/clang"
export HIP_PATH="$(hipconfig -R)"
export ROCM_PATH="%{_prefix}"

%if %{with check}
# Building all the gpu's does not make sense
# Build only the first one
gpu=`rocm_agent_enumerator | head -n 1`
%endif

%endif

%cmake \
    -DCMAKE_INSTALL_LIBDIR=%{_lib} \
    -DCMAKE_SKIP_RPATH=ON \
    -DGGML_AMX_TILE=%{build_dl} \
    -DGGML_AMX_INT8=%{build_dl} \
    -DGGML_AMX_BF16=%{build_dl} \
    -DGGML_AVX=%{build_dl} \
    -DGGML_AVX_VNNI=%{build_dl} \
    -DGGML_AVX2=%{build_dl} \
    -DGGML_AVX512=%{build_dl} \
    -DGGML_AVX512_BF16=%{build_dl} \
    -DGGML_AVX512_VBMI=%{build_dl} \
    -DGGML_AVX512_VNNI=%{build_dl} \
    -DGGML_BACKEND_DIR=%{?ggml_backend_dir} \
    -DGGML_BACKEND_DL=%{build_dl} \
    -DGGML_CPU_ALL_VARIANTS=%{build_dl} \
    -DGGML_BMI2=%{build_dl} \
    -DGGML_F16C=%{build_dl} \
    -DGGML_FMA=%{build_dl} \
    -DGGML_HIP=%{build_hip} \
%if %{with rocm}
    -DCMAKE_HIP_FLAGS="${hip_cflags}" \
    -DCMAKE_SHARED_LINKER_FLAGS_HIP="${hip_ldflags}" \
    -DCMAKE_EXE_LINKER_FLAGS_HIP="${hip_ldflags}" \
%endif
    -DGGML_OPENMP=OFF \
    -DGGML_VULKAN=%{build_vulkan} \
%if %{with vulkan}
    -DGGML_VULKAN_SHADERC_SOURCE_DIR="$(pwd)/thirdparty/shaderc-deps" \
%endif
    -DGGML_CUDA=%{build_cuda} \
%if %{with cuda}
    -DGGML_NATIVE=OFF \
    -DCMAKE_CUDA_COMPILER=/usr/local/cuda-13.5/bin/nvcc \
    -DCMAKE_CUDA_FLAGS="-Xcompiler -fPIC" \
%endif
%if %{with check}
    -DGPU_TARGETS=${gpu} \
%else
    -DGPU_TARGETS=%{rocm_gpu_list} \
%endif
    -DLLAMA_BUILD_EXAMPLES=OFF \
    -DLLAMA_BUILD_IS_DEV=OFF \
    -DLLAMA_BUILD_TESTS=%{build_test} \
    -DLLAMA_BUILD_UI=OFF \
    -DLLAMA_CONNECT=OFF \
    -DLLAMA_USE_PREBUILT_UI=OFF

%cmake_build

%install
%cmake_install

rm -rf %{buildroot}%{_libdir}/libggml_shared.*

# Static libraries are used in build, do not package them
rm -rf %{buildroot}%{_libdir}/lib*.a

# check is transitory: the test binaries are for ctest only
rm -rf %{buildroot}%{_bindir}/test-*

%if %{with check}
%check
%ctest
%endif

%files
%license LICENSE
%{_libdir}/libllama.so.*
%{_libdir}/libllama-common.so.*
%{_libdir}/libmtmd.so.*
%{_libdir}/libggml.so.*
%{_libdir}/libggml-base.so.*
%{_bindir}/llama
%{_bindir}/llama-batched-bench
%{_bindir}/llama-bench
%{_bindir}/llama-cli
%{_bindir}/llama-completion
%{_bindir}/llama-fit-params
%{_bindir}/llama-gguf-split
%{_bindir}/llama-imatrix
%{_bindir}/llama-mtmd-cli
%{_bindir}/llama-perplexity
%{_bindir}/llama-quantize
%{_bindir}/llama-results
%{_bindir}/llama-server
%{_bindir}/llama-tokenize
%{_bindir}/llama-tts
%if %{with dl_backend}
%dir %{_libdir}/ggml
# CPU backend lives next to the GPU ones; the base package owns it so the CLI
# tools run without pulling in a GPU backend subpackage.
%{_libdir}/ggml/libggml-cpu-*.so
%else
%{_bindir}/llama-cvector-generator
%{_bindir}/llama-export-lora
%{_libdir}/libggml-cpu.so.*
%if %{with rocm}
%{_libdir}/libggml-hip.so.*
%endif
%if %{with vulkan}
%{_libdir}/libggml-vulkan.so.*
%endif
%endif

# The GPU backend modules above ship in their own subpackages (declared before
# %%package devel). Each %%files block is named after its package so assignment is
# unambiguous.
%if %{with cuda}
%files cuda
%{_libdir}/ggml/libggml-cuda.so*
%endif

%if %{with vulkan}
%files vulkan
%{_libdir}/ggml/libggml-vulkan.so*
%endif

%if %{with rocm}
%files hip
%{_libdir}/ggml/libggml-hip.so*
%endif

%files devel
%dir %{_libdir}/cmake/llama
%dir %{_libdir}/cmake/ggml
%doc README.md
%{_includedir}/gguf.h
%{_includedir}/ggml*.h
%{_includedir}/llama*.h
%{_includedir}/mtmd*.h
%{_libdir}/libllama.so
%{_libdir}/libllama-common.so
%{_libdir}/libmtmd.so
%{_libdir}/libggml.so
%{_libdir}/libggml-base.so
%{_libdir}/cmake/llama/*.cmake
%{_libdir}/cmake/ggml/*.cmake
%{_libdir}/pkgconfig/llama.pc

%changelog
%autochangelog
