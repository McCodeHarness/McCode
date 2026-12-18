from mccode.agent import context_window, response_limit

def test_context_and_output_are_independent():
    cfg=dict(max_tokens=10000000)
    provider={'base_url':'https://api.experientiallabs.ai/v1'}
    for model,limit in [('deepseek-v4.1-flash-1214',10000000),('deepseek-v4.1-flash-1214-uncensored:free',1000000)]:
        profile=dict(model=model,max_tokens=limit)
        assert context_window(cfg,profile,provider)==1048576
        assert response_limit(cfg,profile,provider)==393216
        assert context_window(cfg,profile,{})==128000
        assert context_window(cfg,profile|dict(context_tokens=256000),provider)==256000
        assert profile['max_tokens']==limit
    assert context_window(cfg,{'context_length':64000},{})==64000
    assert response_limit(cfg,{}, {})==16384
    assert response_limit(cfg,{'max_tokens':8192},{})==8192
