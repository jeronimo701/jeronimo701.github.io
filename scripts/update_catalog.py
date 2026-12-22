"""Build a public-only catalogue using GitHub's public user repository endpoint."""
from __future__ import annotations
import argparse, concurrent.futures, datetime, json, os, pathlib, re, subprocess, time, urllib.request, urllib.error, urllib.parse
ROOT=pathlib.Path(__file__).resolve().parents[1]
OWNER='jeronimo701'


def matches_platform_asset(name, platform):
    name = name.lower()
    if re.search(r'(?:^|[-_.])(sources?|src)(?:[-_.]|$)', name):
        return False
    if platform == 'windows':
        return name.endswith(('.exe', '.msi')) or (name.endswith('.zip') and 'android' not in name)
    return name.endswith({'android': ('.apk',), 'switch': ('.nro',)}.get(platform, ()))


def infer_platforms(repo, releases):
    """Keep newly published apps in the appropriate filters before manual curation."""
    assets=[a['name'] for r in releases if not r['draft'] for a in r['assets']]
    platforms=[p for p in ('android','switch') if any(matches_platform_asset(n,p) for n in assets)]
    if any(n.lower().endswith(('.exe','.msi')) or (n.lower().endswith('.zip') and re.search(r'(windows|win-x64|win64|portable)',n,re.I) and matches_platform_asset(n,'windows')) for n in assets):platforms.insert(0,'windows')
    topics=repo.get('topics',[])
    if 'android' in topics and 'android' not in platforms:platforms.append('android')
    if 'tampermonkey' in topics or 'tampermonkey' in (repo.get('description') or '').lower():platforms.append('scripts')
    return platforms or ['other']


def select_release(releases, selector, fetch_tag):
    """Choose a fixed hardware edition or the newest stable release in a channel."""
    if selector.get('tagPattern'):
        matches=[r for r in releases if not r['draft'] and not r['prerelease'] and re.search(selector['tagPattern'],r['tag_name'])]
        return max(matches,key=lambda r:r['published_at'] or '') if matches else None
    tag=selector.get('tag')
    return next((r for r in releases if r['tag_name']==tag and not r['draft']),None) or (fetch_tag(tag) if tag else None)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--gh-path');args=parser.parse_args()
    def api(endpoint, optional=False):
        for attempt in range(3):
            try:
                if args.gh_path:
                    proc=subprocess.run([args.gh_path,'api',endpoint],capture_output=True,encoding='utf-8',timeout=90)
                    if proc.returncode:
                        if optional and '404' in proc.stderr:return None
                        raise RuntimeError(proc.stderr[:400])
                    return json.loads(proc.stdout)
                headers={'User-Agent':'jeronimo701-project-hub','Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}
                if os.environ.get('GITHUB_TOKEN'):headers['Authorization']='Bearer '+os.environ['GITHUB_TOKEN']
                with urllib.request.urlopen(urllib.request.Request('https://api.github.com/'+endpoint,headers=headers),timeout=60) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                if optional and error.code==404:return None
                if attempt==2:raise
            except (RuntimeError,TimeoutError,urllib.error.URLError,subprocess.TimeoutExpired):
                if attempt==2:raise
            time.sleep(2*(attempt+1))
    # /users/{owner}/repos only lists public repositories, even with an authenticated request.
    repos=[];page=1
    while True:
        batch=api(f'users/{OWNER}/repos?per_page=100&page={page}&type=owner&sort=full_name')
        repos.extend(batch)
        if len(batch)<100:break
        page+=1
    overrides=json.loads((ROOT/'projects.json').read_text('utf-8-sig'))
    def release_view(release):
        if not release:return None
        return {'tag':release['tag_name'],'name':release['name'] or release['tag_name'],'url':release['html_url'],'date':release['published_at'],'assets':[{'name':a['name'],'size':a['size'],'url':a['browser_download_url']} for a in release['assets'] if a['state']=='uploaded']}
    def project(repo):
        name=repo['name']; config=overrides.get(name,{})
        releases=api(f'repos/{OWNER}/{name}/releases?per_page=100')
        def fetch_tag(tag):
            release=api(f'repos/{OWNER}/{name}/releases/tags/'+urllib.parse.quote(tag,safe=''),optional=True)
            return release if release and not release['draft'] else None
        stable=sorted([x for x in releases if not x['draft'] and not x['prerelease']], key=lambda x:x['published_at'] or '', reverse=True)
        latest=api(f'repos/{OWNER}/{name}/releases/latest',optional=True)
        default_latest=latest
        if config.get('releaseTag'):
            latest=select_release(releases,{'tag':config['releaseTag']},fetch_tag)
            if latest is None or latest['prerelease']:raise RuntimeError(f"Published stable release not found: {name} {config['releaseTag']}")
        elif config.get('releasePattern'):
            latest=select_release(releases,{'tagPattern':config['releasePattern']},fetch_tag)
            if latest is None:raise RuntimeError(f"Published stable channel not found: {name} {config['releasePattern']}")
        previews=sorted([x for x in releases if not x['draft'] and x['prerelease']], key=lambda x:x['published_at'] or '', reverse=True)
        preview=previews[0] if not latest and previews else None
        assert not latest or (not latest['draft'] and not latest['prerelease'])
        platforms=config.get('platforms',[])
        if not platforms:
            platforms=infer_platforms(repo,releases)
        channels=[]
        # Separate OS releases can live in the same repository (e.g. KomandDok).
        if len(platforms)>1:
            for platform in platforms:
                match=next((x for x in stable+previews if any(matches_platform_asset(a['name'], platform) for a in x['assets'])),None)
                if match:channels.append({'platform':platform,'url':match['html_url'],'tag':match['tag_name']})
        result = {'id':name,'title':config.get('title',name),'description':config.get('description') or repo.get('description') or 'Исходники и документация проекта.','platforms':platforms,'collections':config.get('collections',platforms),'shelves':config.get('shelves',[]),'category':config.get('category','Другое'),'icon':config.get('icon','terminal'),'color':config.get('color','blue'),'order':config.get('order',100),'note':config.get('note',''),'fork':repo['fork'],'archived':repo['archived'],'url':repo['html_url'],'latestUrl':repo['html_url']+'/releases/latest' if latest else None,'latest':release_view(latest),'preview':release_view(preview),'channels':channels,'updated':latest['published_at'] if latest else repo['pushed_at']}
        cards=[result]
        if latest and (config.get('releaseTag') or config.get('releasePattern')):result['latestUrl']=latest['html_url']
        for override in config.get('releaseCards',[]):
            release=select_release(releases,override,fetch_tag)
            if release is None:raise RuntimeError(f"Published release not found: {name} {override}")
            is_preview=release['prerelease']
            release_url=repo['html_url']+'/releases/latest' if override.get('tagPattern') and default_latest and release['id']==default_latest['id'] else release['html_url']
            cards.append({**result,**{k:v for k,v in override.items() if k not in ('tag','tagPattern')},'latest':None if is_preview else release_view(release),'latestUrl':None if is_preview else release_url,'preview':release_view(release) if is_preview else None,'channels':[],'updated':release['published_at']})
        for override in config.get('previewCards',[]):
            release=next((r for r in releases if r['tag_name']==override['tag'] and not r['draft'] and r['prerelease']),None)
            if release is None:
                raise RuntimeError(f"Published prerelease not found: {name} {override['tag']}")
            cards.append({**result,**{k:v for k,v in override.items() if k!='tag'},'latest':None,'latestUrl':None,'preview':release_view(release),'channels':[],'updated':release['published_at']})
        return cards
    public=[x for x in repos if not x['private'] and x['name']!=OWNER+'.github.io']
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        projects=[card for cards in executor.map(project,public) for card in cards]
    projects.sort(key=lambda p:(p['order'],p['title'].casefold()))
    result={'owner':OWNER,'generatedAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'projects':projects}
    # Only minimal public metadata is emitted. No accounts, tokens or private repo names.
    dest=ROOT/'site/catalog.json';dest.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'Catalogue: {len(projects)} public projects, {sum(bool(p["latest"]) for p in projects)} with stable releases')
if __name__=='__main__':main()
