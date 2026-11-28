# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
import struct,sys
b=open('/sys/kernel/notes','rb').read(); i=0
while i+12<=len(b):
 n,d,t=struct.unpack_from('=III',b,i); i+=12
 name=b[i:i+n]; i+=(n+3)&~3
 desc=b[i:i+d]; i+=(d+3)&~3
 if name.rstrip(b'\0')==b'GNU' and t==3 and len(desc)==d:
  print(desc.hex()); sys.exit(0)
sys.exit('No running kernel build ID')
