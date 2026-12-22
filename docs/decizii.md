# Decizii de proiectare

Fiecare alegere de mai jos e una despre care poți fi întrebat la interviu. Pentru fiecare:
ce am ales, de ce, și ce s-ar face altfel într-o rețea reală.

## 1. Containerlab + FRRouting, nu Packet Tracer sau GNS3

**De ce:** rulează gratuit pe orice Linux, pornește în câteva secunde, iar topologia e un fișier
text pus în git. Oricine clonează repo-ul obține exact aceeași rețea. FRR e software de rutare
folosit în producție (de exemplu, în SONiC și în multe centre de date), cu o sintaxă foarte
apropiată de Cisco IOS.

**Compromis:** nu emulăm un sistem de operare de switch sau router comercial. Switch-ul e un bridge
Linux cu VLAN-uri, iar firewall-ul e `iptables`. Conceptele sunt aceleași; sintaxa diferă.

## 2. Router-on-a-stick, nu switch de nivel 3

Routerul de la fiecare locație are o singură legătură spre switch (trunk 802.1Q) și câte o
subinterfață pe VLAN (`eth1.10`, `eth1.20` ...). E designul clasic de CCNA și arată clar
diferența dintre nivelul 2 (switch-ul separă VLAN-urile) și nivelul 3 (routerul le leagă).

**În producție**, la mai mult trafic, rutarea între VLAN-uri s-ar face pe un switch L3 (SVI-uri),
iar trunk-ul unic ar fi un punct de strangulare și un punct unic de defectare.

## 3. Plan IP

- `10.0.0.0/8` intern, al doilea octet = locația, al treilea = VLAN-ul. Dintr-o adresă îți dai
  seama imediat unde e și ce rol are (`10.20.99.x` = guest în filială).
- `/24` pe VLAN: simplu de citit, 254 de adrese, suficient pentru un birou mic.
- `/30` pe legătura punct-la-punct (2 adrese utile). Se poate și `/31` (RFC 3021), care nu
  irosește adrese; `/30` e mai familiar și merge peste tot.
- Loopback-uri `/32` ca router-id OSPF: rămân stabile chiar dacă o interfață fizică cade.
- Adresele "publice" sunt din RFC 5737 (doar pentru documentare), ca să nu existe conflicte.

## 4. OSPF, o singură zonă (area 0)

**De ce OSPF:** e protocolul interior standard, nu e proprietar (spre deosebire de EIGRP) și e
cerut la CCNA. **De ce o singură zonă:** cu două routere, mai multe zone ar fi complicare fără
beneficiu. Zonele se justifică la zeci de routere, ca să limiteze inundarea cu LSA-uri.

- Interfețele spre VLAN-uri sunt **pasive**: subrețelele sunt anunțate, dar nu se trimit
  pachete Hello spre calculatoare. Un laptop nu poate deveni vecin OSPF și injecta rute false.
- Legătura WAN e de tip **point-to-point**: nu are rost alegerea de DR/BDR pe o legătură cu doi
  membri, iar adiacența se formează mai repede.
- Sediul are ruta statică spre ISP și o anunță în OSPF cu `default-information originate`.
  Filiala învață automat pe unde e Internetul, fără nicio rută statică.

**Întrebare probabilă:** "De ce nu BGP?" BGP e pentru rutarea între organizații (sau între
furnizor și client). Între două locații ale aceleiași firme, OSPF e alegerea normală. BGP spre
ISP ar avea sens doar cu mai mulți furnizori și adrese publice proprii.

## 5. NAT doar în sediu

Toată ieșirea spre Internet trece prin sediu (PAT/masquerade pe `hq-r1`). Avantaj: un singur loc
de control și de jurnalizare. Dezavantaj: traficul filialei spre Internet trece prin WAN. În
practică, multe firme folosesc "local breakout" la filială, mai ales pentru aplicații cloud.

Testul de NAT e indirect: ISP-ul nu are nicio rută spre `10.0.0.0/8`, deci dacă un calculator
intern ajunge la serverul din Internet, înseamnă că adresa lui a fost tradusă.

## 6. DHCP pe fiecare router

`dnsmasq` pe fiecare router servește VLAN-urile locale. E simplu și filiala merge și dacă pică
legătura WAN. Alternativa de producție e un server DHCP central cu `ip helper-address` (DHCP
relay) pe routere, cu o singură evidență a adreselor. E pe lista de pași următori.

Serverele au adrese statice: un server trebuie să fie mereu la aceeași adresă.

## 7. Firewall

- **Implicit totul e blocat** (`FORWARD DROP`), iar regulile permit explicit ce e nevoie.
  E mai sigur decât invers: o regulă uitată înseamnă trafic blocat, nu o breșă.
- **Stateful:** primul lucru permis e traficul de răspuns (`ESTABLISHED,RELATED`). Așa,
  "angajații ajung la servere" nu cere și o regulă "serverele răspund angajaților".
- **Filtrare cât mai aproape de sursă:** fiecare router filtrează ce pleacă din VLAN-urile lui.
  Traficul unui guest din filială e oprit în filială, nu traversează WAN-ul ca să fie oprit în sediu.
- **Regula include interfața de intrare** (`-i eth1.99 -s 10.10.99.0/24`), nu doar adresa sursă.
  Un guest care își schimbă manual adresa IP într-una din VLAN-ul IT intră tot pe `eth1.99`,
  deci tot nu trece.
- Politica e scrisă ca intenție (zone), nu ca reguli. Generatorul o traduce în `iptables`, iar
  testele o traduc în rezultate așteptate. Dacă cineva adaugă un VLAN nou de guest, regulile
  și testele se actualizează singure.

## 8. Configurare generată din YAML (Infrastructure as Code)

Un singur fișier descrie rețeaua; șabloanele Jinja2 produc configurațiile. Avantaje:
- O schimbare (un VLAN nou) e o linie în YAML, nu editări în cinci fișiere.
- Validarea prinde greșeli înainte de deploy: subrețele suprapuse, gateway în afara subrețelei,
  interval DHCP greșit.
- Schimbările trec prin git: se vede cine a schimbat ce și se poate face review.

Configurațiile generate (`clab/`) sunt puse și ele în git, ca cineva să le poată citi direct pe
GitHub fără să ruleze nimic.

`scripts/apply.py` folosește `frr-reload.py`, care compară configurația curentă cu cea nouă și
aplică doar diferențele (similar cu Ansible, Nornir sau un "commit" pe un router).

## Verificat pe laborator

Primul `make deploy` (Containerlab 0.83, FRR 10.2.1, Ubuntu în WSL2): 43 din 54 de teste au trecut din prima.

**Problema găsită:** `hq-it1` nu primea adresă prin DHCP, iar 11 teste picau din cauza asta.
**Cauza:** o condiție de cursă (race condition). Host-ul a pornit înaintea routerului, iar
`udhcpc` a renunțat după 60 de secunde, înainte să pornească `dnsmasq`.
**Confirmarea:** o cerere DHCP repetată de mână a primit adresă, iar după ea au trecut 54/54 teste.
**Reparația:** `udhcpc -b` trece în fundal și reîncearcă până primește adresă, ca un client DHCP real.

**A doua problemă**, apărută la o nouă pornire: calculatoarele din filială nu primeau adresă.
`ps` pe `br-r1` arăta că `dnsmasq` nu rula. **Cauza:** tot o condiție de cursă. FRR (zebra) pune
adresele pe subinterfețe asincron, iar `dnsmasq` pornea înaintea lor și se oprea.
**Confirmarea:** pornit de mână după ce adresele existau, `dnsmasq` a mers, iar testele au trecut 54/54.
**Reparația:** în două straturi. Scriptul routerului așteaptă să apară adresa gateway-ului, iar
`dnsmasq` folosește `bind-dynamic`, care urmărește interfețele și adresele care apar mai târziu.

**A treia problemă** era în test, nu în rețea: verificarea rutei implicite la filială rula imediat
după ce adiacența OSPF devenea Full, înainte să ajungă LSA-ul cu ruta 0.0.0.0/0. Testele de
conectivitate de după ea treceau, deci ruta apărea câteva secunde mai târziu. Acum testele de
rutare reîncearcă până la 60 de secunde, ca să lase timp rețelei să conveargă.

Lecția: o rețea care pornește „de obicei” nu e destul. Rularea repetată a testelor de la zero
(`make destroy && make deploy && make test`) a scos la iveală două probleme de ordine la pornire.

Rămâne de știut: rețeaua de management a Containerlab (`172.20.20.0/24`, pe `eth0`) leagă toate
containerele între ele. Testele folosesc doar adresele din `10.x`, dar e un artefact al laboratorului.
