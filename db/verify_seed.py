"""Quick verification of demo seed output."""
import asyncio, sys, io
sys.path.insert(0, '.')
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

async def check():
    from mcp_server.database import init_db
    await init_db()
    from mcp_server.main import app as mcp_app
    import httpx
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mcp_app),
        base_url='http://mcp-internal', timeout=30.0
    ) as http:
        prods = (await http.get('/productions')).json()
        print(f'Productions: {[p["name"] for p in prods]}')
        agni = next((p for p in prods if 'AGNI' in p['name']), None)
        if not agni:
            print('NO AGNI PRODUCTION FOUND')
            return
        pid = agni['id']
        scenes = (await http.get('/scenes', params={'production_id': pid, 'limit': 50})).json()
        print(f'Scenes: {len(scenes)} -> {[s["scene_number"] for s in scenes[:6]]}')
        checks = (await http.get('/compliance-history', params={'limit': 50})).json()
        approved = sum(1 for c in checks if c['status'] == 'approved')
        blocked = sum(1 for c in checks if c['status'] == 'blocked')
        print(f'Compliance: {len(checks)} total ({approved} approved, {blocked} blocked)')
        actors = (await http.get('/actor-profiles', params={'production_id': pid})).json()
        print(f'Actor profiles: {len(actors)} -> {[a["character_name"] for a in actors[:5]]}')
        assets = (await http.get('/media-assets')).json()
        sb = [a for a in assets if a['type'] == 'storyboard_panel']
        mu = [a for a in assets if a['type'] == 'mood_music']
        print(f'Media assets: {len(sb)} storyboard panels, {len(mu)} mood music')
        dailies = (await http.get('/dailies')).json()
        print(f'Dailies: {len(dailies)} records')
        rehearsals = (await http.get('/rehearsal-sessions')).json()
        print(f'Rehearsal sessions: {len(rehearsals)} records')
        print()
        print('=== ALL CHECKS PASSED ===' if (
            len(scenes) >= 5 and len(checks) >= 5 and len(actors) >= 2
            and len(sb) >= 1 and len(mu) >= 1 and len(dailies) >= 1 and len(rehearsals) >= 1
        ) else '!!! Some data is missing - check above')

asyncio.run(check())
