"""Reproducible CLI browser journeys; never starts against configured retained data."""
from pathlib import Path
import argparse,json,os,secrets,shutil,subprocess,sys,time

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=Path('output/playwright'));parser.add_argument('--csp-mode',choices=('report-only','enforce'),default='enforce');parser.add_argument('--driver-debug',action='store_true');args=parser.parse_args()
    root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));node=shutil.which('node')
    package=root/'node_modules/@playwright/cli/package.json'
    if not node or not package.is_file():raise SystemExit('Install the locked browser tools with npm ci and npm run browser:install first.')
    metadata=json.loads(package.read_text(encoding='utf-8'))
    if metadata['version']!='0.1.25':raise SystemExit('Browser CLI does not match the reviewed lock.')
    cli=package.parent/metadata['bin']['playwright-cli']
    output=(root/args.output).resolve() if not args.output.is_absolute() else args.output.resolve();run=output/('synthetic-'+args.csp_mode+'-'+secrets.token_hex(6));run.mkdir(parents=True,exist_ok=False)
    session='fxport-'+secrets.token_hex(8);environment=os.environ.copy();environment['FLASK_SKIP_DOTENV']='1'
    for field in list(environment):
        if field.startswith('PLAYWRIGHT_') and field!='PLAYWRIGHT_BROWSERS_PATH':environment.pop(field,None)
    environment.pop('NODE_OPTIONS',None)
    environment['NO_UPDATE_NOTIFIER']='1'
    # The pinned CLI supports a dedicated daemon root; never share a user's registry.
    environment['PWTEST_DAEMON_SESSION_DIR']=str(run/'driver-state')
    if args.driver_debug:environment['DEBUG']='pw:browser'
    from tests.conftest import CONFIG_ENVIRONMENT
    for field in CONFIG_ENVIRONMENT:environment.pop(field,None)
    def command(name,*arguments,timeout=120):
        result=subprocess.run([node,str(cli),'-s='+session,*arguments],cwd=run,env=environment,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
        (run/(name+'.log')).write_text(result.stdout+'\n'+result.stderr,encoding='utf-8')
        for path in (run/'driver-state').rglob(session+'.err'):
            (run/(name+'-driver.log')).write_bytes(path.read_bytes())
        if result.returncode or '### Error' in result.stdout:raise RuntimeError('Browser step failed: '+name+'; see synthetic artifacts')
        return result.stdout
    log=(run/'server.log').open('w',encoding='utf-8');server=None;opened=False
    try:
        ready=run/'ready.json';server=subprocess.Popen([sys.executable,str(root/'tests/browser/fixture_server.py'),'--ready-file',str(ready),'--csp-mode',args.csp_mode],cwd=root,env=environment,stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,text=True,encoding='utf-8')
        deadline=time.monotonic()+60
        while not ready.exists():
            if server.poll() is not None or time.monotonic()>deadline:raise RuntimeError('Synthetic server did not become ready; see server.log')
            time.sleep(.1)
        info=json.loads(ready.read_text(encoding='utf-8'));assert info['synthetic'] and info['base_url'].startswith('http://127.0.0.1:')
        config=run/'browser.config.json';config.write_text(json.dumps({'browser':{'browserName':'chromium','isolated':True,'launchOptions':{'headless':True,'channel':'chromium'},'contextOptions':{'viewport':{'width':1440,'height':1000}}}}),encoding='utf-8')
        command('open','open',info['base_url'],'--config='+str(config),'--idle-timeout=0');opened=True
        source=(root/'tests/browser/journeys.js').read_text(encoding='utf-8').replace('__FXPORT_BASE__',info['base_url']).replace('__FXPORT_CSP_MODE__',args.csp_mode)
        scenario=run/'journeys.js';scenario.write_text(source,encoding='utf-8')
        result=command('journeys','run-code','--filename',str(scenario),timeout=240)
        if not result.startswith('### Result\n'):raise RuntimeError('Browser journey did not return a result (including unresolved native dialog).')
        evidence=json.loads(result.splitlines()[1]);assert evidence['status']=='pass' and evidence['script_errors']==0 and evidence['unexpected_network']==0
        (run/'result.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8');print(json.dumps({'status':'pass','mode':args.csp_mode,'artifacts':str(run),'checks':evidence['checks']}));return 0
    except (AssertionError,RuntimeError,subprocess.TimeoutExpired) as error:
        (run/'failure.json').write_text(json.dumps({'status':'fail','category':type(error).__name__})+'\n',encoding='utf-8');print(json.dumps({'status':'fail','artifacts':str(run),'category':type(error).__name__}));return 1
    finally:
        if opened:
            try:command('close','close',timeout=30)
            except (RuntimeError,subprocess.TimeoutExpired):pass
        if server and server.poll() is None:
            try:
                server.stdin.write('stop\n');server.stdin.flush();server.stdin.close();server.wait(timeout=10)
            except (OSError,subprocess.TimeoutExpired):server.kill();server.wait(timeout=10)
        log.close()

if __name__=='__main__':raise SystemExit(main())
