"""Sendezeiten / Plattform-Takt des Orchestrators setzen:
   python -m vf.settings --slots "08:00,10:00,12:30,15:30,18:30,21:00"
   python -m vf.settings --tiktok "08:00,12:30,15:30,21:00"   (TikTok nur zu diesen Zeiten)"""
import argparse

from .client import Orchestrator


def _list(v):
    return [x.strip() for x in (v or '').split(',') if x.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--slots', default='')
    ap.add_argument('--tiktok', default='')
    a = ap.parse_args()
    body = {}
    if _list(a.slots): body['slots'] = _list(a.slots)
    if _list(a.tiktok): body['platform_slots'] = {'tiktok': _list(a.tiktok)}
    r = Orchestrator().call('POST', '/api/engine/settings/slots', body)
    print('Sendezeiten:', r.get('slots'))
    print('Plattform-Takt:', r.get('platform_slots'))


if __name__ == '__main__':
    main()
