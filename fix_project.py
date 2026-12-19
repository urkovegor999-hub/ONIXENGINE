import os
import pathlib
import re
import shutil
import subprocess

ROOT = pathlib.Path.cwd()
ZIP_NAME = "onyx-engine-v1.0.0-rebuild.zip"


def run(cmd, cwd=None, env=None):
    print(">>>", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, env=env, check=True)


def main():
    zip_path = ROOT / ZIP_NAME
    if not zip_path.exists():
        matches = list(ROOT.rglob(ZIP_NAME))
        if not matches:
            raise SystemExit(f"ERROR: {ZIP_NAME} not found")
        zip_path = matches[0]

    extracted = ROOT / "extracted"
    if extracted.exists():
        shutil.rmtree(extracted)
    extracted.mkdir(parents=True)

    run(["unzip", "-o", str(zip_path), "-d", str(extracted)])

    for z in list(extracted.rglob("*.zip")):
        run(["unzip", "-o", str(z), "-d", str(z.parent)])

    gradle_files = list(extracted.rglob("settings.gradle.kts")) + list(extracted.rglob("settings.gradle"))
    if not gradle_files:
        raise SystemExit("ERROR: settings.gradle not found")
    proj = gradle_files[0].parent
    print("Gradle project:", proj)

    # 1. Fix Kotlin DSL syntax
    for f in proj.rglob("*.gradle.kts"):
        s = f.read_text(encoding="utf-8")
        s2 = re.sub(
            r"\bis\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*=",
            lambda m: "is" + m.group(1)[0].upper() + m.group(1)[1:] + " =",
            s,
        )
        if s2 != s:
            f.write_text(s2, encoding="utf-8")
            print("Patched:", f)

    # 2. Fix AndroidManifest exported
    manifest = proj / "app/src/main/AndroidManifest.xml"
    if manifest.exists():
        s = manifest.read_text(encoding="utf-8")
        if "android:exported" not in s:
            s = re.sub(
                r"<activity\b([^>]*?)(/?)>",
                lambda m: "<activity" + m.group(1) + ' android:exported="true"' + m.group(2) + ">",
                s,
            )
            manifest.write_text(s, encoding="utf-8")
            print("Patched AndroidManifest.xml")

    # 3. Preinclude header
    cmake_dir = proj / "engine/platform/android"
    cmake_dir.mkdir(parents=True, exist_ok=True)

    preinclude = cmake_dir / "onyx_preinclude.hpp"
    preinclude.write_text(
        "#pragma once\n"
        "#include <cstdint>\n"
        "#include <cstddef>\n"
        "#include <cmath>\n"
        "#include <cstring>\n"
        "#include <cstdio>\n"
        "#include <cstdlib>\n"
        "#include <algorithm>\n"
        "#include <vector>\n"
        "#include <string>\n"
        "#include <memory>\n"
        "#include <functional>\n"
        "#include <unordered_map>\n"
        "#include <map>\n"
        "#include <array>\n"
        "#include <chrono>\n"
        "#include <thread>\n"
        "#include <mutex>\n"
        "#include <atomic>\n"
        "#include <jni.h>\n"
        "#include <android/log.h>\n"
        "#ifdef __ANDROID__\n"
        "#include <GLES3/gl3.h>\n"
        "#include <EGL/egl.h>\n"
        "#endif\n"
        "#ifndef M_PI\n"
        "#define M_PI 3.14159265358979323846\n"
        "#endif\n"
        "#ifndef LOGI\n"
        '#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, "Onyx", __VA_ARGS__)\n'
        "#endif\n"
        "#ifndef LOGW\n"
        '#define LOGW(...) __android_log_print(ANDROID_LOG_WARN, "Onyx", __VA_ARGS__)\n'
        "#endif\n"
        "#ifndef LOGE\n"
        '#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, "Onyx", __VA_ARGS__)\n'
        "#endif\n",
        encoding="utf-8",
    )
    print("Wrote preinclude header")

    # 4. Rewrite CMakeLists.txt
    cmake_content = (
        "cmake_minimum_required(VERSION 3.22.1)\n"
        "project(onyx CXX)\n"
        "\n"
        "set(CMAKE_CXX_STANDARD 20)\n"
        "set(CMAKE_CXX_STANDARD_REQUIRED ON)\n"
        "\n"
        'file(GLOB_RECURSE ONYX_SOURCES\n'
        '    "${CMAKE_CURRENT_SOURCE_DIR}/../../*.cpp"\n'
        '    "${CMAKE_CURRENT_SOURCE_DIR}/../../*.cc"\n'
        '    "${CMAKE_CURRENT_SOURCE_DIR}/../../*.c"\n'
        ")\n"
        "list(REMOVE_DUPLICATES ONYX_SOURCES)\n"
        "\n"
        'file(GLOB_RECURSE ONYX_HEADERS\n'
        '    "${CMAKE_CURRENT_SOURCE_DIR}/../../*.hpp"\n'
        '    "${CMAKE_CURRENT_SOURCE_DIR}/../../*.h"\n'
        ")\n"
        'include_directories("${CMAKE_CURRENT_SOURCE_DIR}")\n'
        'include_directories("${CMAKE_CURRENT_SOURCE_DIR}/../..")\n'
        "foreach(_hdr ${ONYX_HEADERS})\n"
        '    get_filename_component(_dir "${_hdr}" DIRECTORY)\n'
        '    include_directories("${_dir}")\n'
        "endforeach()\n"
        "\n"
        "add_library(onyx SHARED ${ONYX_SOURCES})\n"
        "target_compile_options(onyx PRIVATE\n"
        "    -std=c++20\n"
        "    -O2\n"
        "    -Wall\n"
        "    -Wextra\n"
        '    -include "${CMAKE_CURRENT_SOURCE_DIR}/onyx_preinclude.hpp"\n'
        ")\n"
        "find_library(log-lib log)\n"
        "target_link_libraries(onyx GLESv3 EGL android ${log-lib})\n"
    )
    (cmake_dir / "CMakeLists.txt").write_text(cmake_content, encoding="utf-8")
    print("Rewrote CMakeLists.txt")

    # 5. Copy assets/dsl/shaders
    assets_dst = proj / "app/src/main/assets"
    assets_dst.mkdir(parents=True, exist_ok=True)

    def copy_tree(src_rel, dst_rel):
        src = proj / src_rel
        if not src.exists():
            return
        dst = assets_dst / dst_rel
        if dst.exists():
            shutil.rmtree(dst)
        dst.mkdir(parents=True, exist_ok=True)
        for item in src.rglob("*"):
            if item.is_file():
                out = dst / item.relative_to(src)
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, out)
        print("Copied:", src, "->", dst)

    copy_tree("engine/render/shaders", "shaders")
    copy_tree("app/dsl", "dsl")
    copy_tree("assets", "assets")

    # 6. Environment and Gradle build
    env = os.environ.copy()
    if not env.get("ANDROID_HOME"):
        default_sdk = pathlib.Path.home() / "Library/Android/sdk"
        if default_sdk.exists():
            env["ANDROID_HOME"] = str(default_sdk)
            env["ANDROID_SDK_ROOT"] = str(default_sdk)
    print("ANDROID_HOME:", env.get("ANDROID_HOME"))

    local_props = proj / "local.properties"
    if not local_props.exists() and env.get("ANDROID_HOME"):
        local_props.write_text(f"sdk.dir={env['ANDROID_HOME']}\n", encoding="utf-8")

    gradlew = proj / "gradlew"
    if gradlew.exists():
        gradlew.chmod(0o755)
        cmd = [str(gradlew), "assembleDebug", "--stacktrace", "--no-daemon"]
    else:
        cmd = ["gradle", "assembleDebug", "--stacktrace", "--no-daemon"]

    print(">>>", " ".join(cmd), "in", proj)
    subprocess.run(cmd, cwd=str(proj), env=env, check=True)
    print("BUILD DONE")


if __name__ == "__main__":
    main()
