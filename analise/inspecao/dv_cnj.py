import re
nums = ["0012345-10.2019.8.26.0053","0023456-21.2020.8.26.0053","00234562120208260053",
        "0034567-32.2018.8.26.0405","0045678-43.2021.5.02.0011","0056789-54.2017.4.03.6100",
        "0067890-65.2016.8.26.0053"]
for n in nums:
    d = re.sub(r"\D","",n)
    N,DD,A,J,TR,O = d[:7],d[7:9],d[9:13],d[13],d[14:16],d[16:20]
    calc = 98 - (int(N+A+J+TR+O)*100) % 97
    ok = int(N+A+J+TR+O+DD) % 97 == 1
    print(n, len(n), "DV no arquivo", DD, "DV calculado %02d" % calc, "valido" if ok else "INVALIDO")
