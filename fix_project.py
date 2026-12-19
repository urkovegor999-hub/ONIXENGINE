import os, pathlib, re, shutil, subprocess

ROOT = pathlib.Path.cwd()

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
  <uses-feature android:glEsVersion="0x00030000" android:required="true"/>
  <application android:label="ONYX ENGINE" android:theme="@android:style/Theme.Material.NoActionBar.Fullscreen">
    <activity android:name=".MainActivity" android:exported="true" android:screenOrientation="portrait">
      <intent-filter>
        <action android:name="android.intent.action.MAIN"/>
        <category android:name="android.intent.category.LAUNCHER"/>
      </intent-filter>
    </activity>
  </application>
</manifest>
"""

MAIN_JAVA = """package com.onyx.demo;
import android.app.Activity;
import android.opengl.GLSurfaceView;
import android.os.Bundle;
import android.view.MotionEvent;
import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.opengles.GL10;
public class MainActivity extends Activity implements GLSurfaceView.Renderer {
  static { System.loadLibrary("onyx"); }
  private GLSurfaceView v;
  public native void nativeInit();
  public native void nativeResize(int w, int h);
  public native void nativeDrawFrame(float t);
  public native void nativeTouch(int a, float x, float y);
  @Override protected void onCreate(Bundle b) {
    super.onCreate(b);
    v = new GLSurfaceView(this);
    v.setEGLContextClientVersion(3);
    v.setEGLConfigChooser(8,8,8,8,16,0);
    v.setRenderer(this);
    v.setRenderMode(GLSurfaceView.RENDERMODE_CONTINUOUSLY);
    setContentView(v);
  }
  @Override public void onSurfaceCreated(GL10 g, EGLConfig c) { nativeInit(); }
  @Override public void onSurfaceChanged(GL10 g, int w, int h) { nativeResize(w,h); }
  @Override public void onDrawFrame(GL10 g) { nativeDrawFrame(System.nanoTime()/1e6f); }
  @Override public boolean onTouchEvent(MotionEvent e) { nativeTouch(e.getActionMasked(), e.getX(), e.getY()); return true; }
  @Override protected void onResume() { super.onResume(); if(v!=null) v.onResume(); }
  @Override protected void onPause() { if(v!=null) v.onPause(); super.onPause(); }
}
"""

CMAKE = """cmake_minimum_required(VERSION 3.22.1)
project(onyx CXX)
set(CMAKE_CXX_STANDARD 20)
add_library(onyx SHARED JniBridge.cpp)
target_compile_options(onyx PRIVATE -std=c++20 -O2)
find_library(log-lib log)
target_link_libraries(onyx GLESv3 EGL android ${log-lib})
"""

JNI_CPP = r'''#include <jni.h>
#include <GLES3/gl3.h>
#include <android/log.h>
#include <cmath>
#include <atomic>
static GLuint prog,vao; static int W=1,H=1;
static std::atomic<int> pressed{0};
static float scale=1.0f,vel=0.0f,lastT=0.0f,tSec=0.0f;
static const char* VS =
"#version 300 es\n"
"precision highp float;\n"
"layout(location=0) in vec2 p;\n"
"out vec2 uv;\n"
"void main(){uv=p*0.5+0.5;gl_Position=vec4(p,0.,1.);}\n";
static const char* FS =
"#version 300 es\n"
"precision highp float;\n"
"in vec2 uv; uniform vec2 R; uniform float T,S; out vec4 o;\n"
"float rb(vec2 p,vec2 b,float r){vec2 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,q.y),0.)-r;}\n"
"void main(){\n"
"vec2 p=(uv-0.5)*vec2(R.x/R.y,1.);\n"
"vec3 c=vec3(.02,.02,.024);\n"
"c+=vec3(.03)*(1.-smoothstep(0.,1.2,length(p-vec2(0.,.15))));\n"
"vec2 cp=p-vec2(0.,.08); float dc=rb(cp,vec2(.34,.24),.09);\n"
"float aa=1.-smoothstep(-.004,.004,dc);\n"
"c=mix(c,vec3(.071,.071,.078)+vec3(.03)*(1.-smoothstep(0.,.25,abs(cp.y-.18))),aa);\n"
"c+=vec3(.35,.35,.38)*(1.-smoothstep(0.,.008,abs(dc)))*smoothstep(-.1,.2,cp.y)*.5;\n"
"vec2 gp=p-vec2(0.,-.20); float dg=rb(gp,vec2(.32,.065),.065);\n"
"c=mix(c,vec3(.10,.10,.11)+vec3(.015)*sin(T),(1.-smoothstep(-.003,.003,dg))*.85);\n"
"c+=vec3(.25)*(1.-smoothstep(0.,.006,abs(dg)))*.4;\n"
"vec2 bp=p-vec2(0.,-.37); float db=length(bp)-.085*S;\n"
"float ba=1.-smoothstep(-.003,.003,db); c=mix(c,vec3(.96,.96,.97),ba);\n"
"vec2 tp=bp/(.085*S);\n"
"float tri=max(-tp.x-.16,abs(tp.y)*1.1+tp.x*.55-.20);\n"
"c=mix(c,vec3(.02),(1.-smoothstep(0.,.04,tri))*ba);\n"
"float gr=fract(sin(dot(gl_FragCoord.xy+T*.001,vec2(12.9898,78.233)))*43758.5453);\n"
"c+=(gr-.5)*.02; o=vec4(c,1.);\n"
"}\n";
static GLuint comp(GLenum t,const char*s){GLuint h=glCreateShader(t);glShaderSource(h,1,&s,0);glCompileShader(h);return h;}
extern "C" JNIEXPORT void JNICALL Java_com_onyx_demo_MainActivity_nativeInit(JNIEnv*,jobject){
  GLuint v=comp(GL_VERTEX_SHADER,VS),f=comp(GL_FRAGMENT_SHADER,FS);
  prog=glCreateProgram();glAttachShader(prog,v);glAttachShader(prog,f);glLinkProgram(prog);
  glDeleteShader(v);glDeleteShader(f);
  float q[]={-1,-1,1,-1,-1,1,1,1};
  glGenVertexArrays(1,&vao);glBindVertexArray(vao);
  GLuint b;glGenBuffers(1,&b);glBindBuffer(GL_ARRAY_BUFFER,b);
  glBufferData(GL_ARRAY_BUFFER,sizeof(q),q,GL_STATIC_DRAW);
  glEnableVertexAttribArray(0);glVertexAttribPointer(0,2,GL_FLOAT,0,0,0);
}
extern "C" JNIEXPORT void JNICALL Java_com_onyx_demo_MainActivity_nativeResize(JNIEnv*,jobject,jint w,jint h){W=w>0?w:1;H=h>0?h:1;glViewport(0,0,W,H);}
extern "C" JNIEXPORT void JNICALL Java_com_onyx_demo_MainActivity_nativeDrawFrame(JNIEnv*,jobject,jfloat t){
  float dt=lastT<=0?0.016f:(t-lastT)/1000.f; if(dt<=0||dt>0.1f)dt=0.016f; lastT=t;tSec+=dt;
  float tg=pressed.load()?0.94f:1.0f;
  vel+=(tg-scale)*180.f*dt-vel*16.f*dt; scale+=vel*dt;
  glViewport(0,0,W,H);glClearColor(.02f,.02f,.024f,1.f);glClear(GL_COLOR_BUFFER_BIT);
  glUseProgram(prog);
  glUniform2f(glGetUniformLocation(prog,"R"),(float)W,(float)H);
  glUniform1f(glGetUniformLocation(prog,"T"),tSec);
  glUniform1f(glGetUniformLocation(prog,"S"),scale);
  glBindVertexArray(vao);glDrawArrays(GL_TRIANGLE_STRIP,0,4);
}
extern "C" JNIEXPORT void JNICALL Java_com_onyx_demo_MainActivity_nativeTouch(JNIEnv*,jobject,jint a,jfloat x,jfloat y){
  float dx=x-W*.5f,dy=y-H*.63f;
  bool in=dx*dx+dy*dy<=(W*.16f)*(W*.16f);
  if(a==0||a==2)pressed.store(in?1:0); else if(a==1||a==3)pressed.store(0);
}
'''

def main():
    z = next(ROOT.rglob("onyx-engine-v1.0.0-rebuild.zip"), None)
    if not z: raise SystemExit("ZIP not found")
    ex = ROOT / "extracted"
    if ex.exists(): shutil.rmtree(ex)
    ex.mkdir()
    subprocess.run(["unzip","-o",str(z),"-d",str(ex)],check=True)
    gf = list(ex.rglob("settings.gradle.kts")) + list(ex.rglob("settings.gradle"))
    proj = gf[0].parent
    for f in proj.rglob("*.gradle.kts"):
        s = f.read_text()
        s = re.sub(r"\bis\s+([a-zA-Z_]\w*)\s*=", lambda m: "is"+m.group(1)[0].upper()+m.group(1)[1:]+" =", s)
        f.write_text(s)
    (proj/"app/src/main/AndroidManifest.xml").write_text(MANIFEST)
    for kt in proj.rglob("MainActivity.kt"): kt.unlink()
    jd = proj/"app/src/main/java/com/onyx/demo/MainActivity.java"
    jd.parent.mkdir(parents=True,exist_ok=True); jd.write_text(MAIN_JAVA)
    cd = proj/"engine/platform/android"; cd.mkdir(parents=True,exist_ok=True)
    (cd/"CMakeLists.txt").write_text(CMAKE)
    (cd/"JniBridge.cpp").write_text(JNI_CPP)
    env = os.environ.copy()
    if not env.get("ANDROID_HOME") and (pathlib.Path.home()/"Library/Android/sdk").exists():
        env["ANDROID_HOME"]=str(pathlib.Path.home()/"Library/Android/sdk")
        env["ANDROID_SDK_ROOT"]=env["ANDROID_HOME"]
    lp = proj/"local.properties"
    if not lp.exists() and env.get("ANDROID_HOME"): lp.write_text(f"sdk.dir={env['ANDROID_HOME']}\n")
    gw = proj/"gradlew"
    if gw.exists(): gw.chmod(0o755); cmd=[str(gw),"assembleDebug","--no-daemon"]
    else: cmd=["gradle","assembleDebug","--no-daemon"]
    subprocess.run(cmd,cwd=str(proj),env=env,check=True)

if __name__=="__main__": main()
