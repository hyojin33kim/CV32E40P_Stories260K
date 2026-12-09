#!/usr/bin/env python3
"""Real TAP through PS EMIO0..4 (D8). This is an IDCODE probe, not OpenOCD."""
import time

class Tap:
    def __init__(self,pins,pause=lambda:time.sleep(0.00001)):
        self.pins=pins;self.pause=pause
        for i,v in ((0,0),(1,1),(2,0),(3,0)):pins[i].write(v)
        self.pause();pins[2].write(1)
    def tick(self,tms,tdi):
        self.pins[0].write(0);self.pins[1].write(tms);self.pins[3].write(tdi);self.pause()
        bit=int(self.pins[4].read());self.pins[0].write(1);self.pause();self.pins[0].write(0)
        return bit
    def reset(self):
        for _ in range(6):self.tick(1,0)
        self.tick(0,0)
    def ir(self,value):
        for tms in (1,1,0,0):self.tick(tms,0)
        for i in range(5):self.tick(int(i==4),(value>>i)&1)
        self.tick(1,0);self.tick(0,0)
    def dr(self,value,n):
        for tms in (1,0,0):self.tick(tms,0)
        result=0
        for i in range(n):result|=self.tick(int(i==n-1),(value>>i)&1)<<i
        self.tick(1,0);self.tick(0,0)
        return result
    def idcode(self):
        self.reset();self.ir(1);value=self.dr(0,32)
        if value!=0xdb3:raise RuntimeError(f'JTAG IDCODE mismatch0x{value:08x}')
        return value

if __name__=='__main__':
    from pynq import GPIO
    pins=[GPIO(GPIO.get_gpio_pin(i),'in' if i==4 else 'out') for i in range(5)]
    try:print(f'IDCODE=0x{Tap(pins).idcode():08x}')
    finally:
        for p in pins:p.release()
