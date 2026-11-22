"""Canonical BGL parser definitions from LogPAI/Loghub (120 templates).

Source: BGL/BGL_2k.log_templates.csv at commit
  dd61d0952749ee7963bde24220d1be5ede023033
  https://github.com/logpai/loghub/blob/dd61d0952749ee7963bde24220d1be5ede023033/BGL/BGL_2k.log_templates.csv
Source CSV SHA-256:
  fe156be23d4401ffeb57f15893127cbcdd59805b53e5195f3504cb7a3bf81f0a
Loghub E<n> maps to B<n>; literal text and <*> wildcards are preserved.
Only fixed parser definitions are bundled; log datasets stay outside Git.
"""

BGL_TEMPLATES: tuple[tuple[str, str], ...] = (
    (
        "B1",
        "<*> ddr error(s) detected and corrected on rank <*>, symbol <*> over <*> seconds",
    ),
    ("B2", "<*> ddr errors(s) detected and corrected on rank <*>, symbol <*>, bit <*>"),
    ("B3", "<*> double-hummer alignment exceptions"),
    ("B4", "<*> floating point alignment exceptions"),
    ("B5", "<*> L3 EDRAM error(s) (dcr <*>) detected and corrected"),
    ("B6", "<*> L3 EDRAM error(s) (dcr <*>) detected and corrected over <*> seconds"),
    (
        "B7",
        "<*> microseconds spent in the rbs signal handler during <*> calls. <*> microseconds was "
        "the maximum time for a single instance of a correctable ddr.",
    ),
    (
        "B8",
        "<*> torus receiver x+ input pipe error(s) (dcr <*>) detected and corrected",
    ),
    (
        "B9",
        "<*> torus receiver y+ input pipe error(s) (dcr <*>) detected and corrected",
    ),
    (
        "B10",
        "<*> torus receiver z+ input pipe error(s) (dcr <*>) detected and corrected",
    ),
    (
        "B11",
        "<*> torus sender z- retransmission error(s) (dcr <*>) detected and corrected over <*> "
        "seconds",
    ),
    (
        "B12",
        "<*> total interrupts. 0 critical input interrupts. <*> microseconds total spent on "
        "critical input interrupts, <*> microseconds max time in a critical input interrupt.",
    ),
    ("B13", "<*> tree receiver <*> in re-synch state event(s) (dcr <*>) detected"),
    (
        "B14",
        "<*> tree receiver <*> in re-synch state event(s) (dcr <*>) detected over <*> seconds",
    ),
    ("B15", "auxiliary processor.........................<*>"),
    ("B16", "byte ordering exception.....................<*>"),
    ("B17", "Can not get assembly information for node card"),
    ("B18", "CE sym <*>, at <*>, mask <*>"),
    ("B19", "ciod: cpu <*> at treeaddr <*> sent unrecognized message <*>"),
    (
        "B20",
        "ciod: duplicate canonical-rank <*> to logical-rank <*> mapping at line <*> of node map "
        "file /<*>",
    ),
    ("B21", "ciod: Error creating node map from file <*>: Bad file descriptor"),
    ("B22", "ciod: Error creating node map from file <*>: Block device required"),
    ("B23", "ciod: Error creating node map from file <*>: No child processes"),
    ("B24", "ciod: Error creating node map from file <*>: Permission denied"),
    (
        "B25",
        "ciod: Error loading /<*>: invalid or missing program image, Exec format error",
    ),
    (
        "B26",
        "ciod: Error loading /<*>: invalid or missing program image, Permission denied",
    ),
    ("B27", "ciod: Error loading /<*>: program image too big, <*> > <*>"),
    (
        "B28",
        "ciod: Error loading <*>: invalid or missing program image, No such file or directory",
    ),
    (
        "B29",
        "ciod: Error reading message prefix after LOAD_MESSAGE on CioStream socket to <*>:<*>: "
        "Link has been severed",
    ),
    (
        "B30",
        "ciod: Error reading message prefix on CioStream socket to <*>:<*>, Connection reset by "
        "peer",
    ),
    (
        "B31",
        "ciod: Error reading message prefix on CioStream socket to <*>:<*>, Connection timed "
        "out",
    ),
    (
        "B32",
        "ciod: Error reading message prefix on CioStream socket to <*>:<*>, Link has been "
        "severed",
    ),
    (
        "B33",
        "ciod: failed to read message prefix on control stream (CioStream socket to <*>:<*>",
    ),
    ("B34", "ciod: generated <*> core files for program <*>"),
    (
        "B35",
        "ciod: In packet from node <*>.<*> (<*>), message code <*> is not <*> or <*> "
        "(softheader=<*> <*> <*> <*>)",
    ),
    ("B36", "ciod: LOGIN chdir(<*>) failed: Input/output error"),
    ("B37", "ciod: LOGIN chdir(<*>) failed: No such file or directory"),
    ("B38", "ciod: Message code <*> is not <*> or <*>"),
    ("B39", "ciod: Missing or invalid fields on line <*> of node map file /<*>"),
    ("B40", "ciod: pollControlDescriptors: Detected the debugger died."),
    ("B41", "ciod: Received signal <*>, code=<*>, errno=<*>, address=<*>"),
    (
        "B42",
        "ciod: Z coordinate <*> exceeds physical dimension <*> at line <*> of node map file "
        "/<*>",
    ),
    ("B43", "core configuration register: <*>"),
    ("B44", "critical input interrupt (unit=<*> bit=<*>): warning for torus y+ wire"),
    ("B45", "critical input interrupt (unit=<*> bit=<*>): warning for torus z- wire"),
    (
        "B46",
        "critical input interrupt (unit=<*> bit=<*>): warning for torus z+ wire, suppressing "
        "further interrupts of same type",
    ),
    (
        "B47",
        "critical input interrupt (unit=<*> bit=<*>): warning for tree C1 wire, suppressing "
        "further interrupts of same type",
    ),
    ("B48", "critical input interrupt enable...<*>"),
    ("B49", "data address space................<*>"),
    ("B50", "data address: <*>"),
    ("B51", "data cache search parity error detected. attempting to correct"),
    ("B52", "data storage interrupt"),
    ("B53", "data store interrupt caused by dcbf.........<*>"),
    ("B54", "data store interrupt caused by icbi.........<*>"),
    ("B55", "data TLB error interrupt"),
    ("B56", "dbcr0=<*> dbsr=<*> ccr0=<*>"),
    ("B57", "debug interrupt enable............<*>"),
    ("B58", "debug wait enable.................<*>"),
    ("B59", "disable store gathering..................<*>"),
    (
        "B60",
        "Error receiving packet on tree network, expecting type <*> instead of type <*> "
        "(softheader=<*> <*> <*> <*>) PSR0=<*> PSR1=<*> PRXF=<*> PIXF=<*>",
    ),
    ("B61", "exception syndrome register: <*>"),
    ("B62", "floating point instr. enabled.....<*>"),
    ("B63", "floating pt ex mode <*> enable......<*>"),
    ("B64", "force load/store alignment...............<*>"),
    ("B65", "fpr29=<*>"),
    ("B66", "fraction rounded.........................<*>"),
    ("B67", "generating core.<*>"),
    ("B68", "guaranteed data cache block touch........<*>"),
    ("B69", "guaranteed instruction cache block touch.<*>"),
    ("B70", "iar <*> dear <*>"),
    ("B71", "icache prefetch depth....................<*>"),
    ("B72", "icache prefetch threshold................<*>"),
    ("B73", "Ido chip status changed: <*> ip=<*> v=<*> t=<*> status=M <*>"),
    (
        "B74",
        "idoproxydb hit ASSERT condition: ASSERT expression=0 Source file=idotransportmgr.cpp "
        "Source line=<*> Function=int IdoTransportMgr::SendPacket(IdoUdpMgr*, BglCtlPavTrace*)",
    ),
    ("B75", "instruction address space.........<*>"),
    ("B76", "instruction address: <*>"),
    ("B77", "instruction cache parity error corrected"),
    (
        "B78",
        "Kernel detected <*> integer alignment exceptions (<*>) iar <*>, dear <*> (<*>) iar <*>, "
        "dear <*> (<*>) iar <*>, dear <*> (<*>) iar <*>, dear <*> (<*>) iar <*>, dear <*> (<*>) "
        "iar <*>, dear <*> (<*>) iar <*>, dear <*> (<*>) iar <*>, dear <*>",
    ),
    ("B79", "lr:<*> cr:<*> xer:<*> ctr:<*>"),
    ("B80", "Lustre mount FAILED : bglio<*> : block_id : location"),
    ("B81", "Lustre mount FAILED : bglio<*> : point <*>"),
    ("B82", "MACHINE CHECK DCR read timeout (mc=<*> iar <*> lr <*>)"),
    ("B83", "machine check enable..............<*>"),
    ("B84", "machine check: i-fetch......................<*>"),
    ("B85", "machine state register: <*>"),
    ("B86", "Machine State Register: <*>"),
    ("B87", "minus normalized number..................<*>"),
    ("B88", "New ido chip inserted into the database: <*> ip=<*> v=<*> t=<*>"),
    ("B89", "NFS Mount failed on bglio<*>, slept <*> seconds, retrying (<*>)"),
    ("B90", "Node card is not fully functional"),
    (
        "B91",
        "Node card status: ALERT <*>, ALERT <*>, ALERT <*>, ALERT <*> is (are) active. Clock "
        "Mode is Low. Clock Select is Midplane. Phy JTAG Reset is asserted. ASIC JTAG Reset is "
        "not asserted. Temperature Mask is not active. No temperature error. Temperature Limit "
        "Error Latch is clear. PGOOD is asserted. PGOOD error latch is clear. MPGOOD is OK. "
        "MPGOOD error latch is clear. The <*>.<*> volt rail is OK. The <*>.<*> volt rail is OK.",
    ),
    (
        "B92",
        "Node card status: no ALERTs are active. Clock Mode is Low. Clock Select is Midplane. "
        "Phy JTAG Reset is asserted. ASIC JTAG Reset is asserted. Temperature Mask is not "
        "active. No temperature error. Temperature Limit Error Latch is clear. PGOOD IS NOT "
        "ASSERTED. PGOOD ERROR LATCH IS ACTIVE. MPGOOD IS NOT OK. MPGOOD ERROR LATCH IS ACTIVE. "
        "The <*>.<*> volt rail is OK. The <*>.<*> volt rail is OK.",
    ),
    (
        "B93",
        "Node card VPD check: U<*> node in processor card slot J<*> do not match. VPD ecid <*>, "
        "found <*>",
    ),
    ("B94", "NodeCard is not fully functional"),
    (
        "B95",
        "PrepareForService shutting down Node card(mLctn(<*>), mCardSernum(<*>), mLp(<*>), "
        "mIp(<*>), mType(<*>)) as part of Service Action <*>",
    ),
    (
        "B96",
        "PrepareForService shutting down NodeCard(mLctn(<*>), mCardSernum(<*>), mLp(<*>), "
        "mIp(<*>), mType(<*>)) as part of Service Action <*>",
    ),
    ("B97", "problem state (<*>=sup,<*>=usr).......<*>"),
    ("B98", "program interrupt"),
    ("B99", "program interrupt: fp cr field .............<*>"),
    ("B100", "program interrupt: fp cr update.............<*>"),
    ("B101", "program interrupt: illegal instruction......<*>"),
    ("B102", "program interrupt: imprecise exception......<*>"),
    ("B103", "program interrupt: privileged instruction...<*>"),
    ("B104", "program interrupt: trap instruction.........<*>"),
    ("B105", "program interrupt: unimplemented operation..<*>"),
    ("B106", "r24=<*> r25=<*> r26=<*> r27=<*>"),
    ("B107", "rts internal error"),
    ("B108", "rts panic! - stopping execution"),
    ("B109", "rts tree/torus link training failed: wanted: <*> got: <*>"),
    (
        "B110",
        "rts: bad message header: expecting type <*> instead of type <*> (softheader=<*> <*> <*> "
        "<*>) PSR0=<*> PSR1=<*> PRXF=<*> PIXF=<*>",
    ),
    ("B111", "rts: kernel terminated for reason <*>"),
    (
        "B112",
        "rts: kernel terminated for reason <*>: bad message header: invalid cpu, type=<*>, "
        "cpu=<*>, index=<*>, total=<*>",
    ),
    ("B113", "shutdown complete"),
    ("B114", "size of scratchpad portion of L3.........<*> (<*>)"),
    ("B115", "special purpose registers:"),
    ("B116", "store operation.............................<*>"),
    ("B117", "suppressing further interrupts of same type"),
    ("B118", "total of <*> ddr error(s) detected and corrected"),
    ("B119", "total of <*> ddr error(s) detected and corrected over <*> seconds"),
    ("B120", "wait state enable.................<*>"),
)
