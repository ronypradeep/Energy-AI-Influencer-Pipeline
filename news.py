"""Extractive news summarizer with local latent semantic analysis."""
import re,html
def clean(t):
    t=re.sub(r'(?is)<(script|style).*?</\1>',' ',t)
    return ' '.join(html.unescape(re.sub('<[^>]*>',' ',t)).split())

AI=r'\b(?:ai|artificial intelligence|machine learning|deep learning|neural networks?|computer vision|foundation models?|autonomous drilling|reinforcement learning)\b'
topics={
 'Seismic imaging':r'\bseismic (?:data|images?|imaging|interpretation|processing|inversion|surveys?|exploration|mapping|analysis|attributes?)\b',
 'Drilling':r'\b(?:drilling|wellbore|drill rigs?)\b',
 'Geothermal':r'\bgeothermal\b',
 'Grid storage':r'\b(?:bess|grid[- ]scale (?:energy storage|batter\w+|storage)|utility[- ]scale (?:energy storage|batter\w+|storage)|battery energy storage systems?|grid batteries)\b'}
def topic_of(text):
    text=re.sub(r'\bai[- ](?:infrastructure|factories|factory|data cent(?:er|re)s?|computing|workloads?|demand|boom|clusters?)\b','',text.lower())
    for name,pattern in topics.items():
        for hit in re.finditer(pattern,text):
            part=text[max(0,hit.start()-240):hit.end()+240]
            if name=='Drilling' and not re.search(r'\b(oil|gas|geothermal|wells?|wellbore|offshore|energy|petroleum|rigs?)\b',text):continue
            if name=='Geothermal' and not re.search(r'prospect|explor|mapp|discover|predict|subsurface|resource assess|siting|reservoir|targeting',part):continue
            if name=='Grid storage' and not re.search(r'optimi|forecast|trading|dispatch|model|predict|algorithm|monitor|operat|management|control',part):continue
            if re.search(AI,part):return name
    if re.search(r'\b(?:bess|transmission.grid battery|grid.scale (?:batter\w+|storage)|utility.scale batter\w+|grid battery|battery energy storage (?:system|project))\b',text) or (re.search(r'\b(?:battery|batteries)\b',text) and re.search(r'\b(?:grid|utility|substation|transmission)\b',text) and re.search(r'\d\s*(?:gwh|mw|mwh|gw)\b',text)):
        return 'Grid storage'
    if re.search(r'\b(?:digital drilling|automated drilling|drilling automation|drilling optimization|robotic drilling)\b',text):return 'Drilling'
    if 'geothermal' in text and re.search(r'prospecting|mapping|exploration|resource assessment',text):return 'Geothermal'
    if re.search(topics['Seismic imaging'],text) and re.search('oil|energy|gas|exploration|reservoir',text):return 'Seismic imaging'
    return None

context={
'Grid storage': 'How could A I help a grid operator? A forecasting model can use past demand and weather to estimate when electricity use will peak. An operator could use that forecast to decide when to charge a battery and when to release energy.',
'Drilling':'How could A I help a drilling team? A model could compare current sensor readings with patterns from previous wells. An unusual change might prompt an engineer to check the equipment. That is different from a rig making every decision on its own.',
'Geothermal':'How could A I help with geothermal mapping? A model could compare geology and temperature measurements across many sites. Researchers could then focus their surveys on promising areas. A prediction still needs field measurements to confirm it.',
'Seismic imaging':'How could A I help with seismic imaging? A model could learn from examples marked by geologists and flag potential faults in new images. Experts could then check whether the patterns reflect real structures or noise.'}
def sentences(body):
    return list(dict.fromkeys(s for s in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9“"])',body) if 5<=len(s.split())<=45 and not re.search(r'https?://|subscribe|read more|first appeared|appeared first|cookies|advertisement|all rights reserved',s,re.I) and s.endswith(('.','!','?','”','"')) and not s.endswith('...')))[:100]
def draft(title,body):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.decomposition import TruncatedSVD
    from sklearn.metrics.pairwise import cosine_similarity
    import numpy as np
    lines=sentences(body)
    if not lines:raise ValueError('No complete article sentences')
    topic=topic_of(title+' '+body)
    if not topic:raise ValueError('Outside the four topics')
    query=title+' '+topic+' AI machine learning artificial intelligence'
    vectors=TfidfVectorizer(stop_words='english').fit_transform(lines+[query])
    mat=vectors
    if len(lines)>4 and vectors.shape[1]>5:
        mat=TruncatedSVD(n_components=min(10,len(lines)//2),random_state=0).fit_transform(vectors)
    sim=cosine_similarity(mat)
    scores=sim[:-1,-1]+0.35*sim[:-1,:-1].mean(axis=1)
    hook='Energy brief. '+title.rstrip('.')+'.'
    chosen=[]
    budget=134-len(hook.split())
    for j in sorted(range(len(lines)),key=lambda j:-(scores[j]+0.45*bool(re.search(AI,lines[j],re.I))+0.45*bool(re.search(topics[topic],lines[j],re.I)))):
        count=len(lines[j].split())
        if count<=budget and all(cosine_similarity(vectors[j],vectors[k])[0,0]<.83 for k in chosen):
            chosen.append(j)
            budget-=count
    script=[hook]+[lines[j] for j in sorted(chosen)]
    if len(' '.join(script[1:]).split())<20:raise ValueError('Insufficient source detail')
    if not chosen or topic_of(' '.join(script))!=topic:raise ValueError('Insufficient relevant content')
    if not re.search(AI,' '.join(script),re.I):
        while len(script)>2 and len(' '.join(script).split())>74:script.pop()
        script+=['Now for some background. This is a possible use, not a claim about this project.']+sentences(context[topic])
    return script+['The original report is linked in the caption.']
