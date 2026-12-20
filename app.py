import json
import streamlit as st
from lesson import TOPICS, CONDITIONS, blank, submit, finish
from gemini_runtime import settings, connect, CallBudget, public_message

st.set_page_config(page_title="AI 錯因偵探",layout="wide",initial_sidebar_state="expanded")
st.markdown("""<style>
.stApp {background:#faf8f0;color:#123e34}
[data-testid=stSidebar]{background:#e7efe8;min-width:280px}
.stMainBlockContainer{max-width:1140px;padding:2rem 3rem 3rem}
[data-testid=stSidebarUserContent]{padding-top:2rem}
h1,h2,h3,h4,p,label,button,textarea,input{font-family:"Microsoft JhengHei",sans-serif!important}
h1,h2,h3{color:#103f35!important;letter-spacing:0!important}
h1{font-size:2.2rem!important}h2{font-size:1.55rem!important}
[data-testid=stBaseButton-primary]{background:#0a5143;border-color:#0a5143;color:white}
[data-testid=stBaseButton-primary]:hover{background:#176453;border-color:#176453}
[data-testid=stCaptionContainer] p{color:#416256}
[data-testid=stForm]{background:white;border-color:#bdcec6}
[data-testid=stHeader]{background:transparent}
@media(max-width:720px){.stMainBlockContainer{padding:3rem 1rem}}
</style>""",unsafe_allow_html=True)
ss=st.session_state
try:
    try:
        secrets = st.secrets if st.secrets else None
    except FileNotFoundError:
        secrets = None
    api_key, model = settings(secrets)
except Exception:
    api_key, model = "", ""
    st.warning("Gemini 設定格式不完整，目前可使用本機規則。")

@st.cache_resource
def request_budget():
    return CallBudget()
def reset():
    ss.lesson=blank()
    ss.epoch=ss.get('epoch',0)+1
    ss.pop('failure',None)
if 'lesson' not in ss:
    reset()
with st.sidebar:
    st.title("AI 錯因偵探")
    st.caption("系統程式設計　／　觀念練習")
    names=[t['title'] for t in TOPICS]
    name=st.radio("選擇一組配對題",names,key='topic',on_change=reset)
    topic=TOPICS[names.index(name)]
    st.divider()
    active=st.toggle("即時 Gemini 評估",disabled=not api_key,key="use_api",on_change=reset) and bool(api_key)
    if active:
        st.caption("使用 "+model+"。送出後，題目、評分資料和當次作答會傳給 Google。請勿填寫個資或機密。")
    else:
        st.caption("本機規則模式，依文字線索提供回饋。"+("尚未設定 Gemini 金鑰。" if not api_key else "不會呼叫模型。"))
    st.button("重新練習",on_click=reset)
    st.caption("切換題組、模式或重新整理會重設進度。")
def client():
    if active:
        request_budget().charge()
        return connect(api_key)
def call(fn,*args):
    try:
        c=client()
        try:
            if c:
                with st.spinner("Gemini 正在檢查本次紀錄…"):
                    fn(*args,client=c,model=model)
            else:
                fn(*args)
        finally:
            if c: c.close()
    except Exception as error:
        ss.failure=True
        st.error((public_message(error) if active else "本次作答未能處理。")+" 已保留輸入和進度。")
        return
    ss.pop('failure',None)
    st.rerun()

state=ss.lesson
idx=state["step"]
mode="Gemini  ·  "+model if active else "本機規則  ·  未呼叫模型"
if idx<2:
    log=state["logs"][idx]
    q=topic["questions"][idx]
    stage=["診斷題","變化題"][idx]
    st.caption(f"{stage}　{idx+1} / 2　　　{mode}")
    st.title(q["title"])
    st.write(q["stem"])
    st.caption(CONDITIONS)
    terminal=False
    if log:
        last=log[-1]
        terminal=last["action"] in ("完成","解釋")
        left,right=st.columns([1,1.16],gap="large")
        with left:
            st.subheader("答案"+("正確" if last["correct"] else "待修正")+"，理由"+last["reasoning"])
            st.text("你的答案　"+last["answer"])
            if last["evidence"]: st.text("原句　「"+last["evidence"]+"」")
            if last["misconception"]: st.text("可能誤解　"+last["misconception"])
        with right:
            action=last["action"]
            st.subheader({"釐清":"先釐清想法","提示":"提示 "+str(sum(e["action"]=="提示" for e in log))+" / 2","完成":"解題要點","解釋":"分步說明"}[action])
            st.text(last["feedback"])
            if terminal:
                st.write("參考答案　**"+q["answer"]+"**")
        st.caption("本題已釐清 "+str(sum(e["action"]=="釐清" for e in log))+" 次，已提示 "+str(sum(e["action"]=="提示" for e in log))+" 次。兩者各以兩次為限。")
    if terminal:
        if not idx:
            if st.button("進入變化題",type="primary"):
                state["step"]=1
                st.rerun()
        elif st.button("產生練習摘要",type="primary"):
            call(finish,state,topic)
    else:
        key=f'{ss.epoch}-{idx}-{len(log)}'
        with st.form("response-"+key):
            answer=st.text_input("你的答案",value=log[-1]["answer"] if log else "",placeholder="請只填數字或兩個字元",max_chars=12,key="answer"+key)
            reason=st.text_area("說說你的理由",value=log[-1]["reason"] if log else "",placeholder="你認為哪一份狀態會改變？不確定時也可以先只填答案。",height=90,max_chars=500,key="reason"+key)
            send=st.form_submit_button("重試本輪" if ss.get('failure') else "送出修正" if log else "送出作答",type="primary")
        if send:
            if not answer.strip():
                st.warning("請先填寫你的答案。")
            else:
                call(submit,state,topic,answer,reason)
    if log:
        with st.expander("查看本題完整紀錄"):
            for k,r in enumerate(log,1):
                st.text(f"第 {k} 次　{r['answer']}　{r['reason']}\n{r['action']}　{r['feedback']}")
else:
    st.caption("完成兩道題目　　　"+mode)
    st.title("本次練習摘要")
    summary=state["summary"]
    left,right=st.columns(2,gap="large")
    for i,col in enumerate([left,right]):
        a=summary["results"][i]
        with col:
            st.subheader(["診斷題","變化題"][i]+"　"+a["status"])
            st.text("初答 "+a["initial"]+"　　最後作答 "+a["final"])
            st.text("原句　"+(a["evidence"] or "尚無理由"))
            st.text("可能誤解　"+a["possible"])
            st.caption(f"釐清 {a['clarifications']} 次　／　提示 {a['hints']} 次")
    st.divider()
    st.subheader("下次練習")
    if active: st.text(summary["concept"])
    st.text(summary["suggestion"])
    st.caption("摘要只反映本次作答。若看過提示或解題說明，建議隔天再獨立試答。")
    st.download_button("匯出 JSON 紀錄",json.dumps({"topic":name,"mode":mode,**state},ensure_ascii=False,indent=2).encode("utf8"),file_name="practice-"+topic["id"]+".json",mime="application/json",type="primary")
