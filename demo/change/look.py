import json,sys,time,os,threading
sys.path.insert(0,"demo/change"); import ripple as r, subprocess
m=r.Machines(sys.argv[1],"look",{"b":None,"a":"b"})
def sh(pre,who,code):
    t=time.time(); d=subprocess.run(["vx",*pre,who,"--","python3","-c",code],capture_output=True,text=True,timeout=100)
    print(">>",pre[0],round(time.time()-t,2),d.returncode,d.stdout[-900:],d.stderr[-700:],flush=True)
ip=json.loads(subprocess.run(["vx","machine","get",m.ids["b"],"--json"],capture_output=True,text=True).stdout)
ip=[x for x in __import__("re").findall(r'10\.64\.\d+\.\d+',json.dumps(ip)) if not x.endswith(".0.1")][0]; print("b is",ip)
name="import socket,time;print(open('/etc/resolv.conf').read());t=time.time()\ntry: print(socket.getaddrinfo('b',8000,type=1))\nexcept Exception as e: print(repr(e))\nprint(time.time()-t)"
tcp=f"import socket,time;t=time.time()\ntry: socket.create_connection(('{ip}',8000),12);print('reached')\nexcept Exception as e: print(repr(e))\nprint(time.time()-t)"
c=r.begin(m.ids["a"],"look",300)
os.system("sysctl net.ipv4.conf.all.rp_filter")
x=("change","exec",c)
print("as it is"); sh(x,m.ids["a"],name)
os.system("sudo ip addr add 10.64.0.1/32 dev vxn-15728640; ip -br addr | grep 10.64")
print("with an address on the device for names"); sh(x,m.ids["a"],name)
os.system("sudo ip addr del 10.64.0.1/32 dev vxn-15728640; sudo sysctl -w net.ipv4.conf.all.rp_filter=0")
print("without, and with the check off for all"); sh(x,m.ids["a"],name)
sh(x,m.ids["a"],tcp); print(r.status(c))
