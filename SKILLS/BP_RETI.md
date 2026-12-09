---
id: BP_RETI
title: Best practice reti (checklist)
keywords: best practice reti, linee guida reti, network best practices, checklist rete, progettazione rete, troubleshooting rete, networking, tcp ip, vlan, firewall
---
# Best practice — Reti

Checklist per progettare, configurare o diagnosticare una rete.

## Indirizzamento e routing
- Documenta subnet, gateway e piano di indirizzamento (IPv4/IPv6).
- Routing statico solo per tratte piccole; dinamico (OSPF/BGP) se scala.
- Evita overlap tra subnet e NAT non necessari.
- Tieni un diagramma aggiornato con link e velocità.

## Switching e segmentazione
- VLAN per funzione/sicurezza, non per persona.
- Trunk solo dove serve; porta access con VLAN nativa dedicata.
- Spanning Tree attivo e loop guard; niente loop non gestiti.
- ACL e firewall applicati al confine, default deny.

## Servizi e sicurezza
- DNS ridondante, DHCP con lease coerenti, NTP sincronizzato.
- Segmenta la rete management; accesso solo da jump host.
- TLS/SSH ovunque; disabilita Telnet, HTTP e SNMPv1/v2.
- Log e backup delle configurazioni prima di ogni modifica.

## Prestazioni e resilienza
- Monitora latenza, perdita pacchetti, jitter e utilisation.
- Ridondanza su link e alimentazione; testa il failover.
- QoS per voce/video; evita oversubscription sui link critici.

## Troubleshooting
- Procedi per livelli: link → IP → routing → DNS → applicazione.
- Usa ping/traceroute/dig/ss e confronta con la baseline.
- Una modifica per volta, con rollback pronto.

## Done
Piano documentato, configurazioni salvate, test di connettività e failover verdi.
