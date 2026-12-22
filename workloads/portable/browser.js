// SPDX-License-Identifier: GPL-3.0-or-later
'use strict';
const stream = new EventSource('events');
const content = document.querySelector('main');
let frame = 0, last = 0, distance = 0, frames = 0, seq = 0;
let direction = 1, position = 0;
function tick(now) {
    const elapsed = last ? Math.min(100, now - last) : 0;
    last = now;
    const limit = Math.max(0, document.documentElement.scrollHeight - innerHeight);
    position = Math.min(limit, Math.max(0, position + direction * elapsed * 0.55));
    if (position >= limit) direction = -1;
    if (position <= 0) direction = 1;
    const before = scrollY;
    scrollTo(0, position);
    distance += Math.abs(scrollY - before);
    frames++;
    frame = requestAnimationFrame(tick);
}
function ack(id) {
    return fetch('ack/'+id+'/'+frames+'/'+Math.round(distance)+'/'+Number(document.hidden),
                 {method:'POST',body:''});
}
stream.onmessage = async event => {
    const {id, page} = JSON.parse(event.data);
    if (id <= seq) return;
    seq = id;
    cancelAnimationFrame(frame);
    document.body.classList.add('paused');
    if (page !== null) {
        const response = await fetch('page/'+page);
        const html = await response.text();
        if (id !== seq || !response.ok) return;
        content.innerHTML = html;
        document.title = 'hC Desktop · Page '+(page+1);
        frames = distance = position = last = 0;
        direction = 1;
        scrollTo(0, 0);
        document.body.classList.remove('paused');
        frame = requestAnimationFrame(tick);
    }
    await ack(id);
};
stream.onerror = () => {
    cancelAnimationFrame(frame);
    document.body.classList.add('paused');
    stream.close();
    document.title = 'hC Desktop · Disconnected';
};
