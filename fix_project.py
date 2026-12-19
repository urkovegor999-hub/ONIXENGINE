import os
import pathlib
import re
import shutil
import subprocess

ROOT = pathlib.Path.cwd()
ZIP_NAME = "onyx-engine-v1.0.0-rebuild.zip"


def main():
    zip_path = next((ROOT.rglob(ZIP_NAME)), None)
    if not zip_path:
        raise SystemExit(f"ERROR: {ZIP_NAME} not found")

    extracted = ROOT / "extracted"
    if extracted.exists():
        shutil.rmtree(extracted)
    extracted.mkdir(parents=True)

    subprocess.run(["unzip", "-o", str(zip_path), "-d", str(extracted)], check=True)
    for z in list(extracted.rglob("*.zip")):
        subprocess.run(["unzip", "-o", str(z), "-d", str(z.parent)], check=True)

    gradle_files = list(extracted.rglob("settings.gradle.kts")) + list(extracted.rglob("settings.gradle"))
    if not gradle_files:
        raise SystemExit("ERROR: settings.gradle not found")
    proj = gradle_files[0].parent
    print("Project:", proj)

    # 1. Fix Kotlin DSL
    for f in proj.rglob("*.gradle.kts"):
        s = f.read_text(encoding="utf-8")
        s2 = re.sub(r"\bis\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*=",
                    lambda m: "is" + m.group(1)[0].upper() + m.group(1)[1:] + " =", s)
        if s2 != s:
            f.write_text(s2, encoding="utf-8")

    # 2. Clean Manifest
    manifest = proj / "app/src/main/AndroidManifest.xml"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '  <uses-feature android:glEsVersion="0x00030000" android:required="true"/>\n'
        '  <application android:label="ONYX ENGINE" android:theme="@android:style/Theme.Material.NoActionBar.Fullscreen">\n'
        '    <activity android:name=".MainActivity" android:exported="true" android:screenOrientation="portrait">\n'
        '      <intent-filter>\n'
        '        <action android:name="android.intent.action.MAIN"/>\n'
        '        <category android:name="android.intent.category.LAUNCHER"/>\n'
        '      </intent-filter>\n'
        '    </activity>\n'
        '  </application>\n'
        '</manifest>\n',
        encoding="utf-8",
    )

    # 3. Replace Kotlin with Java Activity
    for kt in list(proj.rglob("MainActivity.kt")):
        kt.unlink()

    java_dst = proj / "app/src/main/java/com/onyx/demo/MainActivity.java"
    java_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "template_MainActivity.java", java_dst)

    # 4. Replace C++ / CMake templates
    cmake_dir = proj / "engine/platform/android"
    cmake_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "template_CMakeLists.txt", cmake_dir / "CMakeLists.txt")
    shutil.copy2(ROOT / "template_JniBridge.cpp", cmake_dir / "JniBridge.cpp")

    # 5. Build APK
    env = os.environ.copy()
    if not env.get("ANDROID_HOME") and (pathlib.Path.home() / "Library/Android/sdk").exists():
        env["ANDROID_HOME"] = str(pathlib.Path.home() / "Library/Android/sdk")
        env["ANDROID_SDK_ROOT"] = env["ANDROID_HOME"]

    gradlew = proj / "gradlew"
    if gradlew.exists():
        gradlew.chmod(0o755)
        cmd = [str(gradlew), "assembleDebug", "--stacktrace", "--no-daemon"]
    else:
        cmd = ["gradle", "assembleDebug", "--stacktrace", "--no-daemon"]

    subprocess.run(cmd, cwd=str(proj), env=env, check=True)
    print("BUILD DONE")


if __name__ == "__main__":
    main()
