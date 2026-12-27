#include <jni.h>
#include <Python.h>
#include <string.h>
#include <stdlib.h>
static PyObject *dispatch;
static void error(JNIEnv *e,const char*m){jclass c=(*e)->FindClass(e,"java/lang/IllegalStateException");(*e)->ThrowNew(e,c,m);}
JNIEXPORT void JNICALL Java_com_lumen_textworld_PythonBridge_start(JNIEnv*e,jclass t,jstring jhome,jstring jca){
 if(dispatch)return;
 if(Py_IsInitialized()){error(e,"Python startup previously failed; restart the app");return;}
 const char *home=(*e)->GetStringUTFChars(e,jhome,0),*ca=(*e)->GetStringUTFChars(e,jca,0);
 setenv("SSL_CERT_FILE",ca,1);
 (*e)->ReleaseStringUTFChars(e,jca,ca);
 PyConfig cfg; PyConfig_InitIsolatedConfig(&cfg);cfg.write_bytecode=0;cfg.site_import=0;cfg.install_signal_handlers=0;cfg.module_search_paths_set=1;
 PyStatus st=PyConfig_SetBytesString(&cfg,&cfg.home,home);
 const char *parts[]={"stdlib.zip","dynload","game"};
 for(int i=0;i<3 && !PyStatus_Exception(st);i++){char path[4096];if(snprintf(path,sizeof(path),"%s/%s",home,parts[i]) >= sizeof(path)){error(e,"runtime path too long");goto end;}wchar_t *p=Py_DecodeLocale(path,0); if(!p){error(e,"runtime path encoding error");goto end;}st=PyWideStringList_Append(&cfg.module_search_paths,p); PyMem_RawFree(p);}
 if(!PyStatus_Exception(st))st=Py_InitializeFromConfig(&cfg);
 if(PyStatus_Exception(st)){error(e,st.err_msg?st.err_msg:"Python initialization failed");goto end;}
 PyObject *m=PyImport_ImportModule("mobile");if(m){dispatch=PyObject_GetAttrString(m,"dispatch");Py_DECREF(m);}
 if(!dispatch){PyErr_Print();error(e,"M9 import failed");}
 PyEval_SaveThread();
 end: PyConfig_Clear(&cfg);(*e)->ReleaseStringUTFChars(e,jhome,home);
}
/* Request-local event functions. The Python transport may release the GIL
 * during network I/O. Cancellation is an independent Java AtomicBoolean and
 * requires neither another engine call nor a SQLite/world lock. */
typedef struct {
 JavaVM *vm; jobject sink; jmethodID emit,cancelled; int closed,delivery_failed;
} StreamContext;
static JNIEnv* stream_env(StreamContext*c,int*attached){
 JNIEnv*e=NULL;*attached=0;
 jint status=(*c->vm)->GetEnv(c->vm,(void**)&e,JNI_VERSION_1_6);
 if(status==JNI_EDETACHED){
  if((*c->vm)->AttachCurrentThread(c->vm,&e,NULL)!=JNI_OK)return NULL;
  *attached=1;
 }else if(status!=JNI_OK)return NULL;
 return e;
}
static void free_context(PyObject *self){
 StreamContext*c=PyCapsule_GetPointer(self,"textworld.stream");
 if(c)free(c);else PyErr_Clear();
}
static PyObject* emit_python(PyObject*self,PyObject*arg){
 StreamContext*c=PyCapsule_GetPointer(self,"textworld.stream");if(!c)return NULL;
 if(c->closed||c->delivery_failed||!PyUnicode_Check(arg))Py_RETURN_NONE;
 Py_ssize_t n=0;const char*s=PyUnicode_AsUTF8AndSize(arg,&n);if(!s)return NULL;
 if(n<=0||n>262144)Py_RETURN_NONE;
 int attached=0;JNIEnv*e=stream_env(c,&attached);if(!e)Py_RETURN_NONE;
 jbyteArray arr=(*e)->NewByteArray(e,(jsize)n);
 if(arr){
  (*e)->SetByteArrayRegion(e,arr,0,(jsize)n,(const jbyte*)s);
  if(!(*e)->ExceptionCheck(e))(*e)->CallVoidMethod(e,c->sink,c->emit,arr);
  (*e)->DeleteLocalRef(e,arr);
 }
 if((*e)->ExceptionCheck(e)){(*e)->ExceptionClear(e);c->delivery_failed=1;}
 if(attached)(*c->vm)->DetachCurrentThread(c->vm);
 Py_RETURN_NONE;
}
static PyObject* cancelled_python(PyObject*self,PyObject*unused){
 StreamContext*c=PyCapsule_GetPointer(self,"textworld.stream");if(!c)return NULL;
 if(c->closed)Py_RETURN_TRUE;
 int attached=0;JNIEnv*e=stream_env(c,&attached);if(!e)Py_RETURN_TRUE;
 jboolean result=(*e)->CallBooleanMethod(e,c->sink,c->cancelled);
 if((*e)->ExceptionCheck(e)){(*e)->ExceptionClear(e);result=JNI_TRUE;}
 if(attached)(*c->vm)->DetachCurrentThread(c->vm);
 if(result)Py_RETURN_TRUE;Py_RETURN_FALSE;
}
static PyMethodDef emethod={"emit",emit_python,METH_O,NULL};
static PyMethodDef cmethod={"cancelled",cancelled_python,METH_NOARGS,NULL};
static jbyteArray perform(JNIEnv*e,jbyteArray input,jobject sink){
 if(!dispatch){error(e,"Python not initialized");return NULL;}
 PyGILState_STATE gs=PyGILState_Ensure();
 jsize n=(*e)->GetArrayLength(e,input);jbyte*raw=(*e)->GetByteArrayElements(e,input,0);
 PyObject*arg=raw?PyUnicode_DecodeUTF8((const char*)raw,n,"strict"):NULL;
 if(raw)(*e)->ReleaseByteArrayElements(e,input,raw,JNI_ABORT);
 PyObject*out=NULL;
 if(arg&&!sink)out=PyObject_CallOneArg(dispatch,arg);
 if(arg&&sink){
  StreamContext*c=calloc(1,sizeof(*c));
  if(c){
   jclass klass=(*e)->GetObjectClass(e,sink);
   if(klass){c->emit=(*e)->GetMethodID(e,klass,"emit","([B)V");c->cancelled=(*e)->GetMethodID(e,klass,"cancelled","()Z");(*e)->DeleteLocalRef(e,klass);}
   if(!(*e)->ExceptionCheck(e)&&c->emit&&c->cancelled&&(*e)->GetJavaVM(e,&c->vm)==JNI_OK)c->sink=(*e)->NewGlobalRef(e,sink);
   PyObject*cap=c->sink?PyCapsule_New(c,"textworld.stream",free_context):NULL;
   if(cap){
    PyObject*em=PyCFunction_NewEx(&emethod,cap,NULL),*ca=PyCFunction_NewEx(&cmethod,cap,NULL);
    if(em&&ca)out=PyObject_CallFunctionObjArgs(dispatch,arg,em,ca,NULL);
    c->closed=1;(*e)->DeleteGlobalRef(e,c->sink);c->sink=NULL;
    Py_XDECREF(em);Py_XDECREF(ca);Py_DECREF(cap);
   }else{if(c->sink)(*e)->DeleteGlobalRef(e,c->sink);free(c);}
  }
 }
 Py_XDECREF(arg);jbyteArray arr=NULL;
 if(out){
  Py_ssize_t size;const char*s=PyUnicode_AsUTF8AndSize(out,&size);
  if(s&&size<2147483647){arr=(*e)->NewByteArray(e,(jsize)size);if(arr)(*e)->SetByteArrayRegion(e,arr,0,(jsize)size,(const jbyte*)s);}
  Py_DECREF(out);
 }
 if(!arr&&!(*e)->ExceptionCheck(e)){PyErr_Clear();error(e,"M9 request failed");}
 PyGILState_Release(gs);return arr;
}
JNIEXPORT jbyteArray JNICALL Java_com_lumen_textworld_PythonBridge_call(JNIEnv*e,jclass t,jbyteArray input){return perform(e,input,NULL);}
JNIEXPORT jbyteArray JNICALL Java_com_lumen_textworld_PythonBridge_callStreaming(JNIEnv*e,jclass t,jbyteArray input,jobject sink){return perform(e,input,sink);}
