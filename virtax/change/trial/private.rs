//! Nothing a copy in a private scope sends leaves the scope, for real: its
//! tap, a neighbour's in the scope, the original's at the same address, a
//! card to the outside and a fabric that reaches everywhere.

use super::*;

const SCOPE: u32 = 0x00f0_0001;
const NEIGHBOUR_COPY: Ipv4Addr = Ipv4Addr::new(10, 1, 2, 4);
const NOT_COPIED: Ipv4Addr = Ipv4Addr::new(10, 1, 2, 5);

fn private() -> crate::Scope {
    crate::Scope::Evpn(crate::Vni::new(SCOPE).expect("a number"))
}

/// The nets of this world: the original at [`OWN`] and a machine with no
/// copy, and the copies at [`OWN`] and [`NEIGHBOUR_COPY`], which may send
/// out what `egress` says.
fn given(egress: &Egress) -> Routes {
    let mut given = routes(&tap("vx-own"));
    given.nets.truncate(1);
    given.nets[0].egress = Egress::Everything;
    for (name, scope, address) in [
        ("vx-other", crate::Scope::Cluster, NOT_COPIED),
        ("vx-copy", private(), OWN),
        ("vx-copy-b", private(), NEIGHBOUR_COPY),
    ] {
        let mut net = given.nets[0].clone();
        net.owner = name.to_owned();
        net.scope = scope;
        net.address = address;
        net.place = Place::Here { tap: tap(name) };
        if scope == private() {
            net.egress = egress.clone();
        }
        given.nets.push(net);
    }
    given
}

/// Has the fabric reach every address under the scope's number, as no
/// speaker does: so only the tap's own rule keeps the copy in.
fn reached_everywhere(network: &mut Network) {
    let mut ways = [virtax_fabric_maps::Way::default(); virtax_fabric_maps::MOST_WAYS];
    ways[0] = virtax_fabric_maps::Way {
        endpoint: FAR.octets(),
        router: FAR_ROUTER,
        _pad: [0; 2],
        vni: 0,
    };
    let map = network
        .ebpf
        .map_mut(virtax_fabric_maps::LEARNED)
        .expect("the map");
    LpmTrie::<_, virtax_fabric_maps::Reached, virtax_fabric_maps::Ways>::try_from(map)
        .expect("a trie")
        .insert(
            &aya::maps::lpm_trie::Key::new(
                32,
                virtax_fabric_maps::Reached {
                    vni: SCOPE,
                    address: [0; 4],
                },
            ),
            &virtax_fabric_maps::Ways { count: 1, ways },
            0,
        )
        .expect("learned");
}

/// The queues of the taps, in the order of [`given`].
fn tapped(network: &mut Network) -> Vec<std::fs::File> {
    given(&Egress::Nothing)
        .nets
        .iter()
        .map(|net| {
            let Place::Here { tap } = &net.place else {
                panic!("every net is here");
            };
            network.tap(tap, net.scope, net.address).expect("the tap");
            let queue = system::queue(tap).expect("a queue of the tap");
            carries(&mut network.netlink, tap);
            queue
        })
        .collect()
}

/// The machine at [`OWN`], the original or its copy, sends to `to`.
fn send(queue: &std::fs::File, to: Ipv4Addr, payload: &[u8]) {
    send_as(queue, OWN, to, payload);
}

fn send_as(queue: &std::fs::File, from: Ipv4Addr, to: Ipv4Addr, payload: &[u8]) {
    let frame = udp_frame((from, 4444), (to, 7777), payload);
    std::io::Write::write_all(&mut &*queue, &frame).expect("the machine sends");
}

fn heard(queue: &std::fs::File, payload: &[u8]) -> bool {
    receive(queue, Duration::from_millis(300), |seen| {
        seen.payload == payload
    })
    .is_some()
}

/// Whether the far endpoint of the fabric hears anything of `machine`.
fn leaves_by_the_fabric(world: &World, machine: &std::fs::File) -> bool {
    let at = (FAR, maps::VXLAN_PORT);
    heard_at(&world.far, at, Duration::from_millis(500), || {
        send(machine, BEYOND, b"to the fabric");
    })
    .is_some()
}

/// Whether the neighbour on the card to the outside hears `machine`.
fn leaves_by_the_card(world: &World, machine: &std::fs::File) -> bool {
    let at = (NEIGHBOUR, 7777);
    heard_at(&world.outside, at, Duration::from_millis(500), || {
        send(machine, NEIGHBOUR, b"to the outside");
    })
    .is_some()
}

#[test]
#[ignore = "needs CAP_NET_ADMIN and CAP_BPF: ./check runs it with sudo"]
fn a_copy_reaches_the_copies_of_its_scope_and_nothing_else() {
    isolated("private", |settings| {
        let pins = settings.pins.clone();
        let world = World::new("private");
        let mut network =
            Network::open(settings_with_an_endpoint(settings)).expect("the network opens");
        admit(&pins, FAR);
        reached_everywhere(&mut network);
        let taps = tapped(&mut network);
        let [original, other, copy, neighbour] = &taps[..] else {
            panic!("four taps");
        };

        send(copy, NEIGHBOUR_COPY, b"too early");
        assert!(!heard(neighbour, b"too early"), "no routes yet");
        assert!(!leaves_by_the_fabric(&world, copy), "the gate starts shut");
        assert!(!leaves_by_the_card(&world, copy), "the gate starts shut");

        network.apply(&given(&Egress::Nothing)).expect("apply");
        send(copy, NEIGHBOUR_COPY, b"within");
        assert!(heard(neighbour, b"within"), "the copies talk");
        send(copy, NOT_COPIED, b"to a machine with no copy");
        assert!(!heard(other, b"to a machine with no copy"));
        assert!(!leaves_by_the_fabric(&world, copy));
        assert!(!leaves_by_the_card(&world, copy));

        send(original, NOT_COPIED, b"from the original");
        assert!(heard(other, b"from the original"), "the original goes on");
        send_as(other, NOT_COPIED, OWN, b"to the address");
        assert!(heard(original, b"to the address"));
        assert!(!heard(copy, b"to the address"), "nor does it come in");
        assert!(
            leaves_by_the_card(&world, original),
            "the original is heard where its copy was not"
        );
    });
}

/// The fault planted: a copy's routes say what the original may send, as if
/// its scope were any other. The test above must then see it leave.
#[test]
#[ignore = "needs CAP_NET_ADMIN and CAP_BPF: ./check runs it with sudo"]
fn a_copy_whose_gate_is_open_is_heard_outside() {
    isolated("private-open", |settings| {
        let pins = settings.pins.clone();
        let world = World::new("private-open");
        let mut network =
            Network::open(settings_with_an_endpoint(settings)).expect("the network opens");
        admit(&pins, FAR);
        reached_everywhere(&mut network);
        let taps = tapped(&mut network);
        network.apply(&given(&Egress::Everything)).expect("apply");
        assert!(leaves_by_the_fabric(&world, &taps[2]));
    });
}
