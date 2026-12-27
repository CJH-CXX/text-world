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
JNIEXPORT jbyteArray JNICALL Java_com_lumen_textworld_PythonBridge_call(JNIEnv*e,jclass t,jbyteArray input){
 if(!dispatch){error(e,"Python not initialized");return NULL;}PyGILState_STATE gs=PyGILState_Ensure();jsize n=(*e)->GetArrayLength(e,input);jbyte *raw=(*e)->GetByteArrayElements(e,input,0);
 PyObject *arg=PyUnicode_DecodeUTF8((const char*)raw,n,"strict");(*e)->ReleaseByteArrayElements(e,input,raw,JNI_ABORT);
 PyObject *out=arg?PyObject_CallOneArg(dispatch,arg):NULL;Py_XDECREF(arg);jbyteArray arr=NULL;
 if(out){Py_ssize_t size;const char *s=PyUnicode_AsUTF8AndSize(out,&size);if(s && size<2147483647){arr=(*e)->NewByteArray(e,(jsize)size);if(arr)(*e)->SetByteArrayRegion(e,arr,0,(jsize)size,(const jbyte*)s);}Py_DECREF(out);}
 if(!arr && !(*e)->ExceptionCheck(e)){PyErr_Clear();error(e,"M9 request failed");}
 PyGILState_Release(gs);return arr;
}
