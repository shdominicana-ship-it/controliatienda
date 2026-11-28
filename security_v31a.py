"""Bounded rate limits and explicit reverse-proxy trust."""
import ipaddress,time,threading

def client_ip(peer,forwarded,proxy=None):
    try:peer=str(ipaddress.ip_address(peer))
    except ValueError:return "unknown"
    if proxy and peer==proxy and isinstance(forwarded,str):
        try:return str(ipaddress.ip_address(forwarded))
        except ValueError:return peer
    return peer

class RateLimits:
    def __init__(self,capacity=20000,window=300,clock=time.monotonic):
        self.capacity=capacity;self.window=window;self.clock=clock
        self.entries={};self.lock=threading.Lock();self.next_sweep=0
    def take(self,kind,peer,limit):
        now=self.clock();key=(kind,peer)
        with self.lock:
            if now>=self.next_sweep or len(self.entries)>=self.capacity:
                self.entries={k:v for k,v in self.entries.items() if v and now-v[-1]<self.window}
                self.next_sweep=now+60
            old=self.entries.get(key,[])
            current=[t for t in old if now-t<self.window]
            if len(current)>=limit:return False
            if key not in self.entries and len(self.entries)>=self.capacity:return False
            self.entries[key]=current+[now]
            return True
