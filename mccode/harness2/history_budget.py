"""Bound previous context before creating independent trials."""
def trial_prompt(cfg, profile, request, previous):
    from ..agent import profile_config, context_window, response_limit, text_context
    try:
        model,provider=profile_config(cfg,profile)
        left=context_window(cfg,model,provider)-response_limit(cfg,model,provider)
    except (KeyError,ValueError,TypeError,StopIteration):
        left=64000
    # Byte ceiling is conservative for tokenizers, code, CJK and escaped JSON.
    # Reserve space for system instructions, tools, and in-trial work.
    budget=min(96000,max(0,left//2-len(request.encode('utf8'))-8192))
    if budget<300:return request,True
    def bounded(s,n):
        data=s.encode('utf8')
        if len(data)<=n:return s
        return data[:n//3].decode('utf8','ignore')+'\n[…]\n'+data[-(n-n//3-10):].decode('utf8','ignore')
    keep={};clipped=False
    for i in range(len(previous)-1,-1,-1):
        m=previous[i]
        if m.get('role') in ('user','system') and budget>500:
            cap=min(6000,budget//2)
        else:continue
        if len(keep)>=12:break
        raw=text_context([m])
        keep[i]=bounded(raw,cap)
        budget-=len(keep[i].encode())+1
        clipped|=keep[i]!=raw
    for i in range(len(previous)-1,-1,-1):
        if budget<200:break
        if i in keep:continue
        raw=text_context([previous[i]])
        keep[i]=bounded(raw,min(4000,budget-1))
        budget-=len(keep[i].encode())+1
        clipped|=keep[i]!=raw
    clipped|=len(keep)!=len(previous)
    prefix='# Earlier messages for context only. Follow the current request above.'
    if clipped:prefix+=' History shortened for this trial. Check project files for missing details.'
    return request+'\n\n'+prefix+'\n'+'\n'.join(keep[i] for i in sorted(keep)),clipped

