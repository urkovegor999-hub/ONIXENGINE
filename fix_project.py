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

    # 2. Clean AndroidManifest.xml
    manifest = proj / "app/src/main/AndroidManifest.xml"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <uses-feature android:glEsVersion="0x00030000" android:required="true" />\n'
        '    <application\n'
        '        android:label="ONYX ENGINE"\n'
        '        android:allowBackup="true"\n'
        '        android:theme="@android:style/Theme.Material.NoActionBar.Fullscreen">\n'
        '        <activity\n'
        '            android:name=".MainActivity"\n'
        '            android:exported="true"\n'
        '            android:screenOrientation="portrait"\n'
        '            android:configChanges="orientation|screenSize|keyboardHidden">\n'
        '            <intent-filter>\n'
        '                <action android:name="android.intent.action.MAIN" />\n'
        '                <category android:name="android.intent.category.LAUNCHER" />\n'
        '            </intent-filter>\n'
        '        </activity>\n'
        '    </application>\n'
        '</manifest>\n',
        encoding="utf-8",
    )
    print("Wrote clean AndroidManifest.xml")

    # 3. Replace Kotlin Activity with Java Activity (no Kotlin plugin needed)
    kt_file = proj / "app/src/main/java/com/onyx/demo/MainActivity.kt"
    if kt_file.exists():
        kt_file.unlink()
        print("Removed MainActivity.kt")

    java_file = proj / "app/src/main/java/com/onyx/demo/MainActivity.java"
    java_file.parent.mkdir(parents=True, exist_ok=True)
    java_file.write_text(
        "package com.onyx.demo;\n"
        "\n"
        "import android.app.Activity;\n"
        "import android.opengl.GLSurfaceView;\n"
        "import android.os.Bundle;\n"
        "import android.view.MotionEvent;\n"
        "import javax.microedition.khronos.egl.EGLConfig;\n"
        "import javax.microedition.khronos.opengles.GL10;\n"
        "\n"
        "public class MainActivity extends Activity implements GLSurfaceView.Renderer {\n"
        "    static {\n"
        '        System.loadLibrary("onyx");\n'
        "    }\n"
        "    private GLSurfaceView glView;\n"
        "\n"
        "    public native void nativeInit();\n"
        "    public native void nativeResize(int w, int h);\n"
        "    public native void nativeDrawFrame(float timeMs);\n"
        "    public native void nativeTouch(int action, float x, float y);\n"
        "\n"
        "    @Override\n"
        "    protected void onCreate(Bundle savedInstanceState) {\n"
        "        super.onCreate(savedInstanceState);\n"
        "        glView = new GLSurfaceView(this);\n"
        "        glView.setEGLContextClientVersion(3);\n"
        "        glView.setEGLConfigChooser(8, 8, 8, 8, 16, 0);\n"
        "        glView.setRenderer(this);\n"
        "        glView.setRenderMode(GLSurfaceView.RENDERMODE_CONTINUOUSLY);\n"
        "        setContentView(glView);\n"
        "    }\n"
        "\n"
        "    @Override\n"
        "    public void onSurfaceCreated(GL10 gl, EGLConfig config) {\n"
        "        nativeInit();\n"
        "    }\n"
        "\n"
        "    @Override\n"
        "    public void onSurfaceChanged(GL10 gl, int width, int height) {\n"
        "        nativeResize(width, height);\n"
        "    }\n"
        "\n"
        "    @Override\n"
        "    public void onDrawFrame(GL10 gl) {\n"
        "        nativeDrawFrame(System.nanoTime() / 1000000.0f);\n"
        "    }\n"
        "\n"
        "    @Override\n"
        "    public boolean onTouchEvent(MotionEvent event) {\n"
        "        nativeTouch(event.getActionMasked(), event.getX(), event.getY());\n"
        "        return true;\n"
        "    }\n"
        "\n"
        "    @Override\n"
        "    protected void onResume() {\n"
        "        super.onResume();\n"
        "        if (glView != null) glView.onResume();\n"
        "    }\n"
        "\n"
        "    @Override\n"
        "    protected void onPause() {\n"
        "        if (glView != null) glView.onPause();\n"
        "        super.onPause();\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    print("Wrote MainActivity.java")

    # 4. Preinclude header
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
        "#ifndef LOGE\n"
        '#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, "Onyx", __VA_ARGS__)\n'
        "#endif\n",
        encoding="utf-8",
    )

    # 5. Self-contained JniBridge.cpp renderer
    jni_cpp = cmake_dir / "JniBridge.cpp"
    jni_cpp.write_text(
        '#include <jni.h>\n'
        '#include <GLES3/gl3.h>\n'
        '#include <android/log.h>\n'
        '#include <cmath>\n'
        '#include <atomic>\n'
        '\n'
        'static GLuint g_prog = 0;\n'
        'static GLuint g_vao = 0;\n'
        'static int g_w = 1, g_h = 1;\n'
        'static std::atomic<int> g_pressed{0};\n'
        'static float g_btnScale = 1.0f;\n'
        'static float g_btnVel = 0.0f;\n'
        'static float g_lastTime = 0.0f;\n'
        'static float g_timeSec = 0.0f;\n'
        'static int g_frames = 0;\n'
        'static float g_fpsTime = 0.0f;\n'
        '\n'
        'static const char* VS =\n'
        '#version 300 es\\n'
        'precision highp float;\\n'
        'layout(location=0) in vec2 aPos;\\n'
        'out vec2 vUv;\\n'
        'void main(){ vUv = aPos*0.5+0.5; gl_Position = vec4(aPos,0.0,1.0); }\\n';\n'
        '\n'
        'static const char* FS =\n'
        '#version 300 es\\n'
        'precision highp float;\\n'
        'in vec2 vUv;\\n'
        'uniform vec2 uRes;\\n'
        'uniform float uTime;\\n'
        'uniform float uBtnScale;\\n'
        'out vec4 fragColor;\\n'
        'float sdRoundBox(vec2 p, vec2 b, float r){ vec2 q=abs(p)-b+r; return length(max(q,0.0))+min(max(q.x,q.y),0.0)-r; }\\n'
        'float sdCircle(vec2 p, float r){ return length(p)-r; }\\n'
        'void main(){\\n'
        '  vec2 p = (vUv - 0.5) * vec2(uRes.x/uRes.y, 1.0);\\n'
        '  vec3 col = vec3(0.020, 0.020, 0.024);\\n'
        '  float dGlow = length(p - vec2(0.0, 0.15));\\n'
        '  col += vec3(0.03,0.03,0.035) * smoothstep(1.2, 0.0, dGlow);\\n'
        '  vec2 cPos = p - vec2(0.0, 0.08);\\n'
        '  float dCard = sdRoundBox(cPos, vec2(0.34, 0.24), 0.09);\\n'
        '  float cardAA = smoothstep(0.004, -0.004, dCard);\\n'
        '  vec3 cardCol = vec3(0.071, 0.071, 0.078);\\n'
        '  float sheen = smoothstep(0.25, 0.0, abs(cPos.y - 0.18));\\n'
        '  cardCol += vec3(0.03) * sheen;\\n'
        '  col = mix(col, cardCol, cardAA);\\n'
        '  float rim = smoothstep(0.008, 0.0, abs(dCard)) * smoothstep(-0.1, 0.2, cPos.y);\\n'
        '  col += vec3(0.35,0.35,0.38) * rim * 0.5;\\n'
        '  vec2 gPos = p - vec2(0.0, -0.20);\\n'
        '  float dGlass = sdRoundBox(gPos, vec2(0.32, 0.065), 0.065);\\n'
        '  float glassAA = smoothstep(0.003, -0.003, dGlass);\\n'
        '  vec3 glassCol = vec3(0.10,0.10,0.11) + vec3(0.015)*sin(uTime);\\n'
        '  col = mix(col, glassCol, glassAA * 0.85);\\n'
        '  float glassRim = smoothstep(0.006, 0.0, abs(dGlass));\\n'
        '  col += vec3(0.25) * glassRim * 0.4;\\n'
        '  vec2 bPos = p - vec2(0.0, -0.37);\\n'
        '  float dBtn = sdCircle(bPos, 0.085 * uBtnScale);\\n'
        '  float btnAA = smoothstep(0.003, -0.003, dBtn);\\n'
        '  col = mix(col, vec3(0.96,0.96,0.97), btnAA);\\n'
        '  vec2 tPos = bPos / (0.085 * uBtnScale);\\n'
        '  float tri = max(-tPos.x - 0.16, abs(tPos.y)*1.1 + tPos.x*0.55 - 0.20);\\n'
        '  float triMask = smoothstep(0.04, 0.0, tri) * btnAA;\\n'
        '  col = mix(col, vec3(0.02), triMask);\\n'
        '  float grain = fract(sin(dot(gl_FragCoord.xy + uTime*0.001, vec2(12.9898,78.233))) * 43758.5453);\\n'
        '  col += (grain - 0.5) * 0.02;\\n'
        '  fragColor = vec4(col, 1.0);\\n'
        '}\\n';\n'
        '\n'
        'static GLuint compile(GLenum type, const char* src){\n'
        '    GLuint s = glCreateShader(type);\n'
        '    glShaderSource(s, 1, &src, nullptr);\n'
        '    glCompileShader(s);\n'
        '    GLint ok=0; glGetShaderiv(s, GL_COMPILE_STATUS, &ok);\n'
        '    if(!ok){ char buf[512]; glGetShaderInfoLog(s,512,nullptr,buf); LOGE("Shader: %s", buf); }\n'
        '    return s;\n'
        '}\n'
        '\n'
        'extern "C" JNIEXPORT void JNICALL\n'
        'Java_com_onyx_demo_MainActivity_nativeInit(JNIEnv*, jobject){\n'
        '    GLuint vs = compile(GL_VERTEX_SHADER, VS);\n'
        '    GLuint fs = compile(GL_FRAGMENT_SHADER, FS);\n'
        '    g_prog = glCreateProgram();\n'
        '    glAttachShader(g_prog, vs); glAttachShader(g_prog, fs);\n'
        '    glLinkProgram(g_prog);\n'
        '    glDeleteShader(vs); glDeleteShader(fs);\n'
        '    float verts[] = {-1,-1, 1,-1, -1,1, 1,1};\n'
        '    glGenVertexArrays(1, &g_vao);\n'
        '    glBindVertexArray(g_vao);\n'
        '    GLuint vbo=0; glGenBuffers(1,&vbo);\n'
        '    glBindBuffer(GL_ARRAY_BUFFER, vbo);\n'
        '    glBufferData(GL_ARRAY_BUFFER, sizeof(verts), verts, GL_STATIC_DRAW);\n'
        '    glEnableVertexAttribArray(0);\n'
        '    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, nullptr);\n'
        '    glDisable(GL_DEPTH_TEST);\n'
        '    LOGI("ONYX nativeInit ok");\n'
        '}\n'
        '\n'
        'extern "C" JNIEXPORT void JNICALL\n'
        'Java_com_onyx_demo_MainActivity_nativeResize(JNIEnv*, jobject, jint w, jint h){\n'
        '    g_w = w > 0 ? w : 1; g_h = h > 0 ? h : 1;\n'
        '    glViewport(0,0,g_w,g_h);\n'
        '}\n'
        '\n'
        'extern "C" JNIEXPORT void JNICALL\n'
        'Java_com_onyx_demo_MainActivity_nativeDrawFrame(JNIEnv*, jobject, jfloat timeMs){\n'
        '    if(timeMs <= 0.0f) timeMs = 1.0f;\n'
        '    float dt = (g_lastTime <= 0.0f) ? 0.016f : (timeMs - g_lastTime) / 1000.0f;\n'
        '    if(dt <= 0.0f || dt > 0.1f) dt = 0.016f;\n'
        '    g_lastTime = timeMs;\n'
        '    g_timeSec += dt;\n'
        '    float target = g_pressed.load() ? 0.94f : 1.0f;\n'
        '    float stiffness = 180.0f, damping = 16.0f;\n'
        '    g_btnVel += (target - g_btnScale) * stiffness * dt - g_btnVel * damping * dt;\n'
        '    g_btnScale += g_btnVel * dt;\n'
        '    glViewport(0,0,g_w,g_h);\n'
        '    glClearColor(0.02f, 0.02f, 0.024f, 1.0f);\n'
        '    glClear(GL_COLOR_BUFFER_BIT);\n'
        '    glUseProgram(g_prog);\n'
        '    glUniform2f(glGetUniformLocation(g_prog, "uRes"), (float)g_w, (float)g_h);\n'
        '    glUniform1f(glGetUniformLocation(g_prog, "uTime"), g_timeSec);\n'
        '    glUniform1f(glGetUniformLocation(g_prog, "uBtnScale"), g_btnScale);\n'
        '    glBindVertexArray(g_vao);\n'
        '    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);\n'
        '    g_frames++;\n'
        '    g_fpsTime += dt;\n'
        '    if(g_fpsTime >= 1.0f){\n'
        '        LOGI("ONYX FPS: %d", g_frames);\n'
        '        g_frames = 0; g_fpsTime = 0.0f;\n'
        '    }\n'
        '}\n'
        '\n'
        'extern "C" JNIEXPORT void JNICALL\n'
        'Java_com_onyx_demo_MainActivity_nativeTouch(JNIEnv*, jobject, jint action, jfloat x, jfloat y){\n'
        '    bool inBtn = (x > g_w*0.25f && x < g_w*0.75f && y > g_h*0.65f && y < g_h*0.98f);\n'
        '    if(action == 0 || action == 2){\n'
        '        g_pressed.store(inBtn ? 1 : 0);\n'
        '    } else if(action == 1 || action == 3){\n'
        '        g_pressed.store(0);\n'
        '    }\n'
        '}\n',
        encoding="utf-8",
    )
    print("Wrote safe JniBridge.cpp")

    # 6. Rewrite CMakeLists.txt to compile ONLY our safe JniBridge.cpp
    cmake_content = (
        "cmake_minimum_required(VERSION 3.22.1)\n"
        "project(onyx CXX)\n"
        "set(CMAKE_CXX_STANDARD 20)\n"
        "set(CMAKE_CXX_STANDARD_REQUIRED ON)\n"
        "add_library(onyx SHARED JniBridge.cpp)\n"
        "target_compile_options(onyx PRIVATE -std=c++20 -O2 -Wall -Wextra)\n"
        "find_library(log-lib log)\n"
        "target_link_libraries(onyx GLESv3 EGL android ${log-lib})\n"
    )
    (cmake_dir / "CMakeLists.txt").write_text(cmake_content, encoding="utf-8")
    print("Rewrote CMakeLists.txt")

    # 7. Build
    env = os.environ.copy()
    if not env.get("ANDROID_HOME"):
        default_sdk = pathlib.Path.home() / "Library/Android/sdk"
        if default_sdk.exists():
            env["ANDROID_HOME"] = str(default_sdk)
            env["ANDROID_SDK_ROOT"] = str(default_sdk)

    local_props = proj / "local.properties"
    if not local_props.exists() and env.get("ANDROID_HOME"):
        local_props.write_text(f"sdk.dir={env['ANDROID_HOME']}\n", encoding="utf-8")

    gradlew = proj / "gradlew"
    if gradlew.exists():
        gradlew.chmod(0o755)
        cmd = [str(gradlew), "assembleDebug", "--stacktrace", "--no-daemon"]
    else:
        cmd = ["gradle", "assembleDebug", "--stacktrace", "--no-daemon"]

    run(cmd, cwd=str(proj), env=env)
    print("BUILD DONE")


if __name__ == "__main__":
    main()
