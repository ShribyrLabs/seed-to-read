Seed to read: grow a sheet from one seed and read it, from public data only
==========================================================================

What it does
  I wrote this kit to go from one point in a scroll to a read sheet with one command, on streamed data.
  It builds the organisers' sheet tracer (vc_grow_seg_from_seed from ScrollPrize/villa), grows a sheet from
  the seed, cuts 17 CT layers along it and reads them with a public ink reader twice: in the real layer order
  and reversed, as a control. Ink that is really on the sheet should show in the real read and not in the
  reversed one. It streams only the CT and normal-grid chunks it needs, not the whole normal-grid folder
  (19.6 GB on 2026-12-21).

  The worked example is PHerc1447 w058, a public segment with a published ink image. The kit regrows a patch
  of w058 from one seed and scores its read against that image. This is not a new method and not an
  independent check: the tracer and the surface prediction are the organisers' own, the seed sits on w058,
  and the published image was made by another reader (reader-v4). It shows the kit
  gets close to a public reader's picture on a known sheet from public inputs (correlation about 0.77; my
  strokes come out thicker and blurrier), and gives you the same chain to run from your own seed.

Commands, in order
  1. Linux (tested on Ubuntu 24.04, x86-64) and an NVIDIA card (tested on an RTX 5090; without one, DEVICE=cpu
     runs slower, see "What the kit does not do"). You need git and curl to start.
  2. ./setup.sh
     It clones villa at the pinned commit. If build packages are missing it stops and prints the line to run
     once with sudo:
       sudo <WORK>/src/villa/volume-cartographer/scripts/install_build_deps.sh minimal-build
       sudo apt-get install gfortran python3-venv
     Read villa's script before you run it: it changes the system. It rewrites the http:// lines in your
     APT sources (/etc/apt/sources.list, sources.list.d, mirror lists) to https:// (loopback addresses are
     kept), writes /etc/apt/apt.conf.d/80vc-https (3 retries, fail on any update error, the system CA file
     /etc/ssl/certs/ca-certificates.crt), on Ubuntu installs software-properties-common and turns on the
     universe repository, then installs 35 packages and what they depend on (compilers, cmake, ninja, Qt 6
     dev, Boost, Ceres, OpenCV, BLAS and LAPACK and others; the list is in the script).
     Run those, then ./setup.sh again. I have not tested this package install on a bare machine: mine
     already had the packages.
     If setup.sh stops part way (a dropped network, for example), run it again: it redoes any step that
     did not finish and skips most that did (step 5 streams the CT axis again each time, so it needs
     the network). A download that HerculeX started and did not finish (villa's
     ink code, the ink_9um checkpoint) is moved aside to a name ending .cut-<time>, which you can delete.
  3. ./run_example.sh          the w058 example; output in work/example_w058/
  4. ./run_seed.sh <scroll> x y z [generations]   (optional) the same chain from your own seed; output in
     work/seed_<scroll>_<x>_<y>_<z>_g<generations>/. x y z are full-size voxels in villa's order.
     python3 tools/list_inputs.py lists the scrolls whose inputs are on the open bucket (its count also takes
     in two bucket folders that are not scrolls, _apps and cass94snumero).
     Villa keeps only sheets of 0.3 cm2 or more; a smaller grow (12 generations on some seeds) stops with
     villa's reason from grow.log: give more generations or another seed.
     The picture (seed_read.png) is put in the same handedness as w058's published image: when most of the
     sheet faces the rough axis the mirrored way it is flipped top to bottom, and run_seed.sh prints for
     example "SIDE 0.974: mirrored in the grid order; picture flipped top to bottom". When the share sits near
     a half it prints "undecided" and does not flip: the picture may be a mirror image, and which read is
     called real is then close to a coin toss. This assumes the
     written side faces the axis, as it does on w058. Only the PNG is flipped: read/p_b.npy, p_a.npy and
     grow/ keep the grid's order.
     Limit near the core: the rough axis can be far off (60 to 1265 voxels from the public axis on the
     eight scrolls checked), and a small sheet near the core can then be flipped, or left, the wrong way
     with full confidence: 9 of 12 seeds placed near PHerc0139's core at 20 generations. The flip and the
     layer order come from the same side, so then the two reads are swapped too: the top panel, called the
     real read, is the reversed control. 6 near-core seeds at 75 generations were right, and of 106 random
     seeds at 20 generations on seven scrolls 101 came out
     right, 5 undecided, 0 wrong. run_seed.sh prints the sheet's distance from the rough axis, and a
     warning below 75 generations. I chose a warning, not a rule: a distance limit set on PHerc0139 (400 voxels) does not
     carry to scrolls whose rough axis is off by over 1000, and stopping all small grows from flipping
     would throw away the right answers away from the core.
     The picture is not turned upright: the sheet comes out in the grid's own rows and columns, so writing
     can be on its side or upside down (of 60 random seeds, 24 came out upright, 23 on their side, 13
     upside down).
     STEP_SIZE in kit.conf must stay 20: villa refuses any step size but the one the normal grids were made
     with, and the public ones are made at 20. Both run scripts stop at once with that message otherwise.
     Both run scripts reuse a grown sheet only when it was grown from the same settings and seed (they print
     "reusing"); after a change the old sheet is moved to grow.old-<time> and a new one is grown.
     run_seed.sh clears a seed folder's earlier picture and reads once the inputs and the axis are in, just
     before the grow. The folder name holds the seed and generations, not READER: a Studio run replaces a
     Reader v3 picture of the same seed.
     list_inputs.py prints a WARNING for a scan far from the readers' 9 um (PHercParis4 is 2.4 um): the kit
     cuts the full-size level, so strokes come out 3.6 to 3.9 times too large and 17 layers span 41 um
     instead of about 150. Do not trust reads on such a scan.
  Settings live in kit.conf. WORK, JOBS, READER, GPU_LOCK and DEVICE can be exported first, e.g.
  export WORK=/data/kit JOBS=8, then ./setup.sh and ./run_example.sh in the same shell (a relative WORK is
  taken from the folder you run in); edit the rest. The path of WORK must not contain a space (villa's build
  stops on it); setup.sh refuses one.
  Everything, caches included, goes under WORK (default: work/ inside the kit); nothing else is written
  in the kit folder. A shared card: set GPU_LOCK
  to a lock file and each read runs under flock on it. JOBS (build threads) defaults to every core; with 32
  threads under an 18 GB memory cap the compiler ran out of memory, JOBS=8 was fine.

What you get from the example
  work/example_w058/area.txt     AREA line: grown area against my first run of this example -> PASS/FAIL
  work/example_w058/score.txt    FIT and INK MATCH lines -> PASS/FAIL
  work/example_w058/w058_read.png  published image / real read / reversed read, in w058's frame
  work/example_w058/grow/        the grown sheet (tifxyz)
  work/example_w058/read/        the cut (cut.npy) and the two reads (p_b.npy real, p_a.npy reversed)

The w058 result (clean run from an empty home, villa e1fc3e4, READER=v3)
  Run 2026-12-21, printed by run_example.sh (the INK MATCH line was then labelled LETTERS; renamed since):
    AREA 6.597309 cm2 known 6.608010 dev -0.162 % gate +-5.0 % -> PASS
    FIT grown samples within 8 vox of the known sheet 0.733 (gate >= 0.6), median 3.42 vox (gate <= 4.0)
    INK MATCH on 253220 samples: corr(b,ink) 0.7727, corr(a,ink) 0.0269 (reversed control),
      corr(b,ink shifted) -0.0162 (shift baseline), corr(CT,ink) -0.0090 (CT baseline), margin 0.05 -> PASS
  b is the real read, a the reversed read, ink the published image.
  In the picture the published strokes come back in the real read and not in the reversed one. The reversed
  read is the brighter of the two here (a check run of mine: 0.2428 of it above 0.5 against 0.1481 of the real
  read): look for the strokes, not the brightness. The correlation is not fooled by it (0.0249).
  How it is scored (tools/score_known.py): FIT is the share of grown points within 8 voxels of w058 (needs
  0.60 or more) and their median distance (needs 4 voxels or less). INK MATCH is the correlation of the real
  read with the published image, which must beat by 0.05 the reversed read, the image shifted, and the raw CT.
  The correlation uses only points within 8 voxels of w058, so the part of the grow that drifted off (about
  a quarter) is left out of it. Two earlier clean runs on older tracer pins gave fit shares of 0.731 and
  0.733, median 3.43 voxels both times.
  The area check compares with my own first run: it is a repeat check, not a correctness check. It holds
  only for the default 75 generations and seed. With other GENERATIONS or SEED_XYZ in kit.conf the example
  regrows and prints a note. The area check then proves nothing: 76 generations passed it, 100 failed, and
  of seven other seeds I grew at 75 on earlier tracer pins three came out inside its 5 % and four outside.
  On FAIL the run stops there; on PASS it goes on and the FIT line decides. Each run first clears the earlier run's
  area.txt, score.txt, w058_read.png and reads, so a stopped run leaves no old PASS beside new settings.

Time and disk (same clean run: 32 cores with JOBS=8, RTX 5090, home broadband)
  Total 18 min 20 s.
  setup.sh 7.9 min: villa fetch 0.3, build 3.0, venv 3.2, HerculeX and Reader v3 0.6, axis 0.7, w058 7 s.
  run_example.sh 10.5 min: grow 3.7, cut and two reads 2.8, score and picture 3.9.
  Disk 20 GB, all under WORK: caches 6.2 (streamed normal grids 4.7, pip 1.5), build 5.3, venv 5.1, villa
  source 1.7, example output 0.49, HerculeX and Reader v3 0.45. Nothing was written to the home folder.
  Downloads about 14 GB in all (a check run of mine: setup 4.3, example 10.1). The cut fetches each CT chunk
  about 2.5 times (4.6 GB for 1.84 GB of data), because tools/sampler.py empties its chunk store after every
  strip of 4 rows; it keeps memory low and costs download.
  setup.sh checks for 25 GB free before it starts. Card memory: a clean check run of mine measured a peak of
  4430 MiB for the whole card (sampled every 0.5 s); torch reported 2609 MiB allocated, 3782 reserved.
  Very large grows need much memory: the cut peaked at 17.7 GB at 240 generations against 2.7 GB at 75.

What failed along the way
  - My first geometry test asked for 0.60 of w058 to be covered by the grow. It missed (0.258 and 0.255, counting
    only the part of w058 inside the patch's z range; 0.223 over all of w058)
    because a 75 generation patch is about a third of w058's size. The test now goes the other way.
  - The tracer drifts. Over w058, 0.64 of a 75 generation grow stays within 5 voxels of the sheet; at 150
    generations only 0.31. Four seeds I placed near w058's edges all grew onto other wraps.
  - Choosing the cut direction per grid point reversed the layer order inside a patch on crushed sheet (0.22
    to 0.45 of the cells on the three patches I measured). The cut now takes one direction per patch, the side
    most cells face towards the axis. The cells facing away are still read in reversed order: a check of mine
    found them to be 2.7 % of all cells at 75 generations but 30 % at 150.
  - Missing or refused CT chunks come back as zeros, which gives a blank picture. Both run scripts now stop
    with "blank read" when the cut is empty, with "flat cut" when the cut has no contrast, and print the log
    tail when a cut or read fails. The check that neither read has anything above 0.05 is kept but did not
    fire in practice: on a flat cut Reader v3 still painted up to 0.92.

What the kit does not do
  - It does not find ink or letters. Away from a known sheet the two reads are a hint only: the reader paints
    bright shapes on part of any input (with the Studio reader, 0.04 to 0.32 of a read sat above 0.5 on the
    runs I checked, in both orders). Brightness is not evidence. On some seeds the reversed read was as
    bright as the real one, and two gave blank pictures.
  - run_seed.sh is not scored: there is no published answer to compare with. I ran it on a few other
    scrolls, unscored. 150 generations gave about five times the area of 75 (32.08 against 6.60 cm2 in a
    check run of mine) and took several times as long.
  - The rough axis decides which read is called real. Near the core or on squashed sheet it can sit on the
    wrong side, which swaps the two labels with no warning at 75 generations or more.
  - The grow is not bit-for-bit repeatable: with 4 threads the area moves by a fraction of a percent between
    runs (hence the 5 % area margin) and the reads differ a little.
  - The default reader (Reader v3) and the reader behind the published image (reader-v4, trained on
    centrelines from Reader v3's training scrolls) are related, so a high match is partly expected. The
    reversed control is what the check rests on. With READER=studio the same example passed on an earlier
    tracer pin (corr 0.6745, reversed 0.0007); I have not rerun Studio on this pin.
  - Needs: Linux, sudo once, an NVIDIA driver that runs CUDA 13.0 wheels (tested 595.112.07), an NVIDIA card
    (tested only on a 32 GB RTX 5090; the measured peak was 4430 MiB, above) or DEVICE=cpu (below), 61 GB
    RAM tested. Reader v3 runs at HerculeX's batch size 4; Studio runs at batch size 32 (tools/read_both.sh),
    which I have not measured for card memory.
    Without a card, DEVICE=cpu: one CPU-only run of the example passed; the cut and both reads took 4 min
    22 s. macOS and Windows are untested.
  - It needs the open-data bucket, GitHub, Hugging Face (Reader v3 and ink_9um) and the pip indexes (PyPI
    and download.pytorch.org) to stay as they are. The kit pins commits and checks sha256 of
    the weights and the w058 files, but cannot pin the bucket.

Licences
  The kit's own code is MIT (LICENSE): setup.sh, run_example.sh, run_seed.sh, kit.conf and everything in
  tools/. It ships nothing else. setup.sh fetches the rest on your machine:
  - villa, https://github.com/ScrollPrize/villa at commit e1fc3e4328d60b4e46c02f604e4ad1378db816dd. The
    repository is MIT at the top level; volume-cartographer, which holds the tracer, is GPL-3. The kit builds
    and runs the tracer as a separate program and contains none of its code.
  - Default reader (READER=v3): HerculeX, https://github.com/adambetka2/HerculeX at commit
    533562a8f6b6389b2fcc86356fd398723869341e (MIT, Adam Betka). Its own fetch code downloads the Reader v3
    weights (MIT, huggingface.co/domenicor046/reader-v3), villa's ink code (MIT) and the ink_9um checkpoint
    (MIT, huggingface.co/scrollprize/ink_9um). sha256 checked. Nothing non-commercial is fetched for it.
    HerculeX asks for Python below 3.12; it ran under the kit's 3.12.
  - Studio (only with READER=studio): https://github.com/priyankaranke/vesuvius-studio-multiscroll-cpt at
    commit bf66f753. Code MIT. Its weights (release studio-softloss-20261023, sha256
    96b326286e38de99047f7cab36170c53749a18d5f43e5fde0c7c20f2980b0e90) are CC BY-NC 4.0: non-commercial,
    with attribution.
  - Python packages: torch 2.13.0 (cu130) and the pins in kit.conf; requirements.lock is the full list from a
    tested venv, and setup.sh installs with it as constraints so every version matches. The cu130 torch wheels
    pull in NVIDIA's CUDA libraries, whose licence is NVIDIA's own (LicenseRef-NVIDIA-Proprietary). setup.sh
    downloads them from the PyTorch index.
  - Data: Vesuvius Challenge open data (https://scrollprize.org/data), CC BY-NC 4.0 per the bucket's
    LICENSE.txt: the PHerc1447 masked CT (20250521151220-8.640um-1.2m-116keV-masked.zarr), its m7 surface
    prediction and normal grids (20250521151220-surface-20260413222639-surface-m7-L0-th0.2), and segment
    20260928183143-w058 with its reader-v4 image. The pictures and reads the kit makes from them fall under
    the same licence. There is no public PHerc1447 umbilicus: tools/axis_from_ct.py makes a rough axis from
    the masked CT, the centre of the non-zero voxels in each level-4 slice between z 11000 and 14500.

Notes
  setup.sh prints "Error importing huggingface_hub.hf_api: No module named 'httpcore2'" once or twice. It
  comes from the huggingface_hub package, which timm loads. The reads do not use the hub and run fine.
