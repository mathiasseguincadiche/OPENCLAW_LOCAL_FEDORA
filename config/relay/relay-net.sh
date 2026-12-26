#!/usr/bin/env bash
# G05-T6a (D-G05-R03, option C) : réseau privé du relais. Lancé par root, par
# clawfedora-relay-net.service, depuis une copie appartenant à root.
#
# Le Gateway reste en boucle locale. Le relais vit seul dans l'espace « clawrelay »
# (10.77.0.2 et 10.77.0.3). Une règle propre à ce lien redirige son seul port utile vers 127.0.0.1 :
# le Gateway voit l'adresse 10.77.0.2, qu'aucun autre programme du poste ne peut prendre.
# Sans ce réseau, rien n'est ouvert.
set -Eeuo pipefail
PATH=/usr/sbin:/usr/bin

NS=clawrelay
LINK=clawrelay0
TABLE=clawfedora_relay
[[ $# -eq 1 && "$1" =~ ^(up|down)$ ]] || { echo "usage: relay-net.sh up|down" >&2; exit 2; }
((EUID == 0)) || { echo "root requis" >&2; exit 2; }

down() {
  # Deleting the link removes its routes and settings; the pair disappears with it.
  ip link delete "$LINK" 2>/dev/null || true
  ip netns delete "$NS" 2>/dev/null || true
  nft delete table inet "$TABLE" 2>/dev/null || true
}

down
[[ "$1" == up ]] || exit 0
trap 'down' ERR

# A network of this computer already covers these addresses: never shadow it.
if [[ -n "$(ip -4 route show match 10.77.0.0/29 scope link)" ||
      -n "$(ip -4 route show root 10.77.0.0/29)" ]]; then
  echo "10.77.0.0/29 est déjà utilisé sur ce poste" >&2
  false
fi

# The rules come first: the link never exists without them.
nft -f - <<RULES
table inet $TABLE {
  chain to_gateway {
    type nat hook prerouting priority dstnat; policy accept;
    iifname "$LINK" ip saddr 10.77.0.2 ip daddr 10.77.0.1 tcp dport 18789 dnat ip to 127.0.0.1:18789
  }
  chain guard {
    type filter hook prerouting priority mangle; policy accept;
    # The relay reaches the Gateway and nothing else: not the host, not the network,
    # over IPv4 or IPv6.
    iifname "$LINK" ct state established,related accept
    iifname "$LINK" ip saddr 10.77.0.2 ip daddr 10.77.0.1 tcp dport 18789 accept
    iifname "$LINK" drop
    # Nobody outside this computer reaches the relay, even if it forwards packets.
    iifname != "lo" ip daddr 10.77.0.0/29 drop
  }
}
RULES
ip netns add "$NS"
ip link add "$LINK" type veth peer name relay0 netns "$NS"
sysctl -qw "net.ipv4.conf.$LINK.route_localnet=1"
ip -n "$NS" link set relay0 up
# One address per identity (see the Caddyfile); 10.77.0.2, the first, is the source
# address of the relay towards the Gateway.
ip -n "$NS" addr add 10.77.0.2/29 dev relay0
ip -n "$NS" addr add 10.77.0.3/29 dev relay0
ip addr add 10.77.0.1/29 dev "$LINK"
ip link set "$LINK" up
