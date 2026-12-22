# SPDX-License-Identifier: GPL-3.0-or-later
"""Private one-document helper. Only the parent controls the Office process."""
import json
import os
from pathlib import Path
import sys
import time
import traceback

PAGES = (2,3,4,3,2,1)
TEXT_PAGES = (2,1)


def targets(app):
    return TEXT_PAGES if app.startswith('editor-') else PAGES


def emit(event, **details):
    print('HCUNO '+json.dumps(dict(event=event,cpu_s=round(time.process_time(),6),**details)),flush=True)


def navigate(doc,app,deadline):
    view = doc.getCurrentController()
    if app!='draw':
        cursor = view.getViewCursor()
    else:
        pages = doc.getDrawPages()
    # Budget from the start of the Office process. Slow loads get a minimum
    # dwell for each operation, bounded by the parent watchdog.
    start = time.monotonic()
    sequence = targets(app)
    span = max(1.1,deadline-start-0.85) if app.startswith('editor-') else max(4.2,deadline-start)
    settle = min(2.,span*.18)
    step = (span-settle)/len(sequence)
    for i,target in enumerate(sequence):
        time.sleep(max(0.,start+settle+i*step-time.monotonic()))
        emit('attempt',page=target)
        if app!='draw':
            if not cursor.jumpToPage(target):
                raise RuntimeError(f'Writer refused page {target}')
        else:
            page = pages.getByIndex(target-1)
            view.setCurrentPage(page)
        time.sleep(.25)
        ok = cursor.getPage()==target if app!='draw' else view.getCurrentPage()==page
        if not ok:
            raise RuntimeError(f'{app} did not confirm page {target}')
        emit('confirmed',page=target)
    time.sleep(max(.1,start+span-time.monotonic()))


def worker(app,path,pipe,deadline):
    import uno
    from com.sun.star.connection import NoConnectException
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext('com.sun.star.bridge.UnoUrlResolver',local)
    while True:
        try:
            ctx = resolver.resolve('uno:'+pipe+'StarOffice.ComponentContext')
            break
        except NoConnectException:
            if time.monotonic() >= deadline:
                raise RuntimeError('UNO connection timeout')
            time.sleep(.15)
    emit('connected')
    desktop = ctx.ServiceManager.createInstanceWithContext('com.sun.star.frame.Desktop',ctx)
    options = []
    if app.startswith('editor-'):
        for key, value in [('FilterName','Text (encoded)'),('FilterOptions','UTF8,LF,,'),('Silent',True)]:
            prop = uno.createUnoStruct('com.sun.star.beans.PropertyValue')
            prop.Name, prop.Value = key, value
            options.append(prop)
    doc = desktop.loadComponentFromURL(path.as_uri(),'_blank',0,tuple(options))
    if doc is None or doc.getURL()!=path.as_uri():
        raise RuntimeError('Private document not loaded')
    emit('loaded')
    navigate(doc,app,deadline)
    emit('closing')
    doc.close(True)
    emit('closed')
    # Avoid finalizing remote proxies after the document disappears.
    os._exit(0)


if __name__=='__main__':
    try:
        if sys.argv[1:]==['--check']:
            import uno
            from com.sun.star.connection import NoConnectException
            if not uno.getComponentContext():
                raise RuntimeError('No UNO context')
            print(uno.__file__,flush=True)
            os._exit(0)
        worker(sys.argv[1],Path(sys.argv[2]),sys.argv[3],float(sys.argv[4]))
    except BaseException:
        emit('error')
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
