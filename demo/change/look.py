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
sh(("machine","exec"),m.ids["a"],name); sh(("machine","exec"),m.ids["a"],tcp)
c=r.begin(m.ids["a"],"look",120); c=c["id"] if isinstance(c,dict) else c
os.system("sudo sysctl -w net.ipv4.conf.all.log_martians=1; sudo timeout 60 tcpdump -i any -n -e 'port 53 or port 8000 or arp' > /tmp/dump 2>&1 &"); time.sleep(2)
sh(("change","exec",c),m.ids["a"],name); print(r.status(c))
sh(("change","exec",c),m.ids["a"],tcp); print(r.status(c))
os.system("ip -br addr; ip route show table all | grep -v ffff | head -60; for i in /sys/class/net/vx*; do echo $i $(cat $i/statistics/rx_packets $i/statistics/tx_packets $i/statistics/rx_dropped $i/statistics/tx_dropped); done; sudo nft list ruleset | head -120; for k in /proc/sys/net/ipv4/conf/vx*/rp_filter; do echo $k $(cat $k); done; ss -lunp | grep :53; sudo journalctl -u virtax-worker --no-pager | grep -E 'dropped packets|not told|tried' | tail -20 | cut -c60-400")

os.system("sudo pkill tcpdump; sleep 1; head -60 /tmp/dump; sudo dmesg | tail -15; cat /proc/net/stat/nf_conntrack | head -3; ip rule; nstat -az | grep -iE 'filter|martian|InAddrErr|InNoRoutes|InDiscards|UdpNoPorts|InErrors'; ss -lunpe | grep :53")
