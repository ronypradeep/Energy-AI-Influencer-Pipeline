"""Local English audio and animation."""
import os,sys,subprocess,traceback
from pathlib import Path
from urllib.parse import urlparse
from news import draft,topic_of,sentences as extract_sentences
root=Path(__file__).resolve().parent
def narrate(lines):
    for i,line in enumerate(lines):
        Path(f'{i}.txt').write_text(line,encoding='utf8')
    if os.name=='nt':
        # Only this fixed code reaches PowerShell. Article text is read as data.
        ps=r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$v=New-Object System.Speech.Synthesis.SpeechSynthesizer
$voice=$v.GetInstalledVoices() | Where-Object {$_.Enabled -and $_.VoiceInfo.Culture.Name -like 'en-*'} | Select-Object -First 1
if (!$voice) {throw 'Please install an English Windows speech voice'}
$v.SelectVoice($voice.VoiceInfo.Name)
$fmt=[System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
foreach($f in (Get-ChildItem -Filter '*.txt' | Where-Object {$_.BaseName -match '^[0-9]+$'})){
$v.SetOutputToWaveFile([IO.Path]::ChangeExtension($f.FullName,'wav'),$fmt)
$v.Speak([IO.File]::ReadAllText($f.FullName))
$v.SetOutputToNull()
}
$v.Dispose()
"""
        subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',ps],check=True)
    else:
        for i in range(len(lines)):
            subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i',f'flite=textfile={i}.txt:voice=slt','-ar','16000',f'{i}.wav'],check=True)
def render(topic,source,sections=None):
    """Draw original animation, timed to local English audio."""
    import math, wave, array, subprocess, shutil, os, textwrap
    from pathlib import Path
    from PIL import Image, ImageDraw, ImageFont
    from functools import lru_cache
    import sys

    ff=shutil.which('ffmpeg')
    if not ff:
        import imageio_ffmpeg
        ff=imageio_ffmpeg.get_ffmpeg_exe()
    fps=20
    ink='#071c29'
    mint='#57eac1'
    gold='#ffc164'
    white='#eefaff'
    @lru_cache(None)
    def font(size):
        for name in ['DejaVuSans-Bold.ttf','arialbd.ttf','/System/Library/Fonts/Supplemental/Arial Bold.ttf']:
            try: return ImageFont.truetype(name,size)
            except OSError: pass
        raise RuntimeError('Install DejaVu Sans Bold or Arial Bold')
    audio=array.array('h')
    sentences=Path('script.txt').read_text(encoding='utf8').splitlines()
    lines=[]
    cuts=[]
    clips=[]
    for i in range(len(sentences)):
        with wave.open(f'{i}.wav') as w:
            assert w.getparams()[:3]==(1,2,16000)
            clips.append(w.readframes(w.getnframes()))
    # Fit narration to 59.5 seconds using pitch-preserving tempo and brief pauses.
    target=952000
    speech_target=target-6400*len(clips)
    speed=sum(len(c)//2 for c in clips)/speech_target
    for attempt in range(3):
        clips=[subprocess.check_output([ff,'-loglevel','error','-i',f'{i}.wav','-af',f'atempo={max(.5,speed)}','-f','s16le','-ar','16000','-ac','1','-']) for i in range(len(clips))]
        actual=sum(len(c)//2 for c in clips)
        if actual<=target-1800*len(clips):break
        speed*=actual/speech_target
    if actual>target:raise ValueError('Unable to fit narration into one minute.')
    padding=(target-actual)//len(clips)
    frame_sections=[]
    for index,(sentence,clip) in enumerate(zip(sentences,clips)):
        start=len(audio)
        audio.frombytes(clip)
        parts=textwrap.wrap(sentence,64)
        used=0
        for part in parts:
            used+=len(part.split())
            if sections:frame_sections.append(sections[index])
            lines.append(part)
            cuts.append(round((start+len(clip)//2*used/len(sentence.split()))/800))
        audio.extend([0]*padding)
        cuts[-1]=round(len(audio)/800)
    print('Duration:',cuts[-1]/20,'seconds',flush=True)
    with wave.open('track.wav','wb') as w:
        w.setparams((1,2,16000,0,'NONE','NONE'))
        w.writeframes(audio.tobytes())
    proc=subprocess.Popen([ff,'-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','540x960','-r','20','-i','-','-i','track.wav','-c:v','libx264','-preset','veryfast','-pix_fmt','yuv420p','-c:a','aac','-ar','44100','-movflags','+faststart','-t','59.8','reel.mp4'],stdin=subprocess.PIPE)
    for n in range(cuts[-1]):
        i=next(j for j,c in enumerate(cuts) if n<c)
        age=n-(cuts[i-1] if i else 0)
        t=n/fps
        frame=Image.new('RGB',(540,960),ink)
        d=ImageDraw.Draw(frame)
        def label(x,y,s,size,color=white):
            d.text((x,y),s,font=font(size),fill=color,anchor='mm')
        label(270,62,'P U L S E    /    ENERGY LAB     +     AI',19,mint)
        if sections:
            number,topic,source=frame_sections[i]
        label(270,131,f'{number} / {topic}' if sections else topic,34 if sections else 40)
        d.rounded_rectangle((24,195,516,509),25,'#103447')
        if topic=='Grid storage':
            for j in range(3):
                x=88+130*j
                d.rounded_rectangle((x,267,x+96,451),14,outline=white,width=4)
                d.rectangle((x+32,254,x+64,265),white)
                for k in range(6):
                    color=mint if k<3+2.8*math.sin(t*1.4-j*.65) else '#245061'
                    d.rectangle((x+10,418-27*k,x+86,439-27*k),color)
            label(270,536,'ILLUSTRATION   /   CHARGE CYCLES',16,'#9dc1d1')
        else:
            for j in range(12):
                d.line([(x,242+j*19+18*math.sin(x/45+t+j*.3)) for x in range(42,500,3)],mint if j%3 else gold,3)
            label(270,536,'PULSE   /   ENERGY BRIEF',16,'#9dc1d1')
        # Nova's visor blinks and mouth follows audio amplitude.
        y=628+round(3*math.sin(t*3))
        d.rounded_rectangle((193,y-55,347,y+55),45,mint)
        d.rounded_rectangle((203,y-45,337,y+45),38,ink)
        for x in (243,297):
            h=2 if n%87<4 else 10
            d.ellipse((x-7,y-21-h,x+7,y-21+h),fill=white)
        h=min(16,1+max(map(abs,audio[n*800:(n+1)*800]),default=0)//650)
        d.rounded_rectangle((250,y+17-h,290,y+17+h),7,gold)
        label(116,y,'NOVA',19,mint)
        label(427,y,'DRAFT',19,mint)
        words=lines[i]
        size=29
        while size>10:
            rows=textwrap.wrap(words, max(12,int(660/size)))
            if max(d.textlength(r,font=font(size)) for r in rows)<490 and len(rows)<=4: break
            size-=1
        for k,r in enumerate(rows):
            label(270,785+(k-(len(rows)-1)/2)*38+max(0,6-age)*2,r,size,gold if k==min(len(rows)-1,int(age*len(rows)/(cuts[i]-(cuts[i-1] if i else 0)))) else white)
        label(270,894,'SOURCE   /   '+source[:32],16,'#a2c2cf')
        d.line((36,923,36+468*n/cuts[-1],923),mint,4)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait(): raise RuntimeError('Encoding failed')
    Path('track.wav').unlink()

def main():
    if not os.getenv('PULSE_JOB'):sys.exit('Run python dashboard.py instead.')
    src=Path(sys.argv[-1])
    sections=None
    if src.suffix=='.json':
        import json
        report=json.loads(src.read_text(encoding='utf8'))
        title,url,topic=report['title'],report['url'],report['topic']
        lines,sections,credits=[],[],[]
        for j,item in enumerate(report['parts'][:3]):
            script=draft(item['title'],item['body'])
            facts=script[1:-1]
            facts=facts[:next((k for k,f in enumerate(facts) if f.startswith('Now for some background')),len(facts))]
            limit=46 if len(report['parts'])==2 else 32
            chosen=next((line for line in facts if len(line.split())<=limit),item['title'])
            if len(chosen.split())>limit:chosen=min(facts,key=lambda f:len(f.split()))
            line=['First, ','Next, ','Finally, '][j]+chosen.rstrip('.')+'.'
            lines.append(line)
            sections.append((j+1,item['topic'],urlparse(item['url']).hostname))
            # Add concrete supporting information when a short lead leaves room.
            allowance=(55 if len(report['parts'])==2 else 40)-len(chosen.split())
            extras=[f for f in extract_sentences(item['body']) if f!=chosen and 7<=len(f.split())<=allowance and not f.startswith(('Of this','This ','It ','Over that'))]
            if extras:
                lines.append(max(extras,key=lambda f:len(f.split())))
                sections.append(sections[-1])
            credits.append(f"{j+1}. {item['title']}\n{item['date']} · {item['url']}")
        lines.append('Find all the original reports in the caption.')
        sections.append(sections[-1])
        caption='\n\n'.join(credits)
    else:
        title,url,body=src.read_text(encoding='utf8').split('\n',2)
        lines=draft(title,body)
        topic=topic_of(title+' '+body)
        caption=title+'\nSource: '+url
    if sum(len(x.split()) for x in lines)<96:
        from news import context
        note=context.get(sections[0][1] if sections else topic)
        if note and note.split('?')[0] not in ' '.join(lines):
            extra=['For context, here is a possible application.']+extract_sentences(note)
            lines[-1:-1]=extra
            if sections:sections[-1:-1]=[sections[0]]*len(extra)
    folder=root/'episodes'/os.environ['PULSE_JOB']
    folder.mkdir(parents=True)
    os.chdir(folder)
    Path('script.txt').write_text('\n'.join(lines),encoding='utf8')
    Path('caption.txt').write_text(caption+'\nAutomated draft | Synthetic narration | Review required\n#Energy #AI',encoding='utf8')
    print('Draft:',folder,flush=True)
    
    import PIL
    print('Generating local speech...',flush=True)
    narrate(lines)
    print('Rendering Nova...',flush=True)
    render(topic,urlparse(url).hostname,sections)
    print('Open',folder/'reel.mp4')
    if os.name=='nt' and not os.getenv('PULSE_JOB'): os.startfile(str(folder/'reel.mp4'))
if __name__=='__main__':
    try: main()
    except Exception as e:
        with (root/'studio.log').open('a',encoding='utf8') as f: traceback.print_exc(file=f)
        sys.exit(f'Stopped: {e}. Check studio.log. No post was sent.')
