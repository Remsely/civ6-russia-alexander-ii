"""Alexander II neutral head, hand-marked orthographic correspondences.

Triplets are (distance from front-view midline, profile u, image row), in
pixels. The first triplet is on the Blender Studio realistic male cage,
orthographically projected at 1900 px/m around its eye line. The second
is read on heads/front.png and heads/profile-nose-right.png. Bilateral
landmarks are paired. Hair, whiskers and the moustache never define the
surface of the underlying skin. Obscured jaw and lips use the hairless
study. The three-quarter view is reserved for inspection.
"""

# Anatomical landmark               donor           portrait
LANDMARKS = (
    ("vertex of scalp",              (0, 197, 57),   (0, 215, 66)),
    ("frontal slope",                (0, 345, 108),  (0, 323, 110)),
    ("forehead at hairline",         (0, 376, 142),  (0, 355, 141)),
    ("frontal eminence",             (0, 397, 183),  (0, 381, 183)),
    ("glabella",                     (0, 409, 230),  (0, 400, 237)),
    ("nasion",                       (0, 399, 262),  (0, 399, 253)),
    ("nasal bridge",                 (0, 420, 291),  (0, 419, 283)),
    ("rhinion",                      (0, 440, 316),  (0, 440, 310)),
    ("pronasale",                    (0, 448, 329),  (0, 451, 329)),
    ("columella",                    (0, 426, 350),  (0, 425, 346)),
    ("subnasale",                    (0, 421, 359),  (0, 415, 353)),
    ("philtrum",                     (0, 422, 370),  (0, 416, 372)),
    ("upper vermilion",              (0, 430, 390),  (0, 420, 390)),
    ("stomion",                      (0, 420, 402),  (0, 417, 398)),
    ("lower vermilion",              (0, 427, 412),  (0, 419, 408)),
    ("labiomental fold",             (0, 411, 439),  (0, 410, 430)),
    ("pogonion",                     (0, 413, 458),  (0, 418, 450)),
    ("gnathion",                     (0, 397, 480),  (0, 405, 475)),
    ("menton",                       (0, 356, 497),  (0, 373, 485)),
    ("occipital pole",               (0, 30, 210),   (0, 65, 225)),
    ("upper occiput",                (0, 77, 112),   (0, 113, 112)),
    ("lower occiput",                (0, 50, 310),   (0, 83, 312)),
    ("occiput at nape",              (0, 78, 385),   (0, 117, 391)),
    ("parietal eminence",            (146, 176, 176),(145, 180, 185)),
    ("lateral forehead",             (108, 339, 162),(108, 320, 158)),
    ("temple",                       (139, 293, 235),(125, 272, 235)),
    ("superciliary arch, medial",    (37, 395, 245), (35, 389, 247)),
    ("superciliary arch, central",   (65, 385, 242), (62, 374, 243)),
    ("superciliary arch, lateral",   (97, 354, 253), (97, 344, 253)),
    ("eye centre",                   (62.5,367.5,267),(58.5,348,267)),
    ("corneal apex",                 (62.5,390,267), (58.5,371,267)),
    ("medial canthus",               (30, 382, 274), (32, 371, 271)),
    ("upper lid at pupil",           (63, 389, 258), (59, 370, 258)),
    ("lower lid at pupil",           (63, 389, 279), (59, 370, 275)),
    ("lateral canthus",              (89, 362, 269), (87, 343, 272)),
    ("inferior orbit",               (64, 380, 291), (62, 370, 290)),
    ("malar eminence",               (99, 367, 309), (99, 350, 305)),
    ("zygoma laterally",             (136, 303, 313),(123, 293, 313)),
    ("alar groove",                  (35, 393, 340), (31, 395, 338)),
    ("alar dome",                    (28, 411, 339), (25, 410, 337)),
    ("inferior ala",                 (27, 405, 352), (23, 406, 346)),
    ("nasolabial plane",             (51, 398, 363), (47, 388, 358)),
    ("mouth corner",                 (58, 395, 405), (50, 392, 403)),
    ("chin laterally",               (54, 382, 461), (53, 386, 453)),
    ("mandibular body",              (96, 319, 455), (88, 308, 454)),
    ("gonion",                       (116,232,414),  (104,225,419)),
    ("superior helix",               (165,207,257),  (155,192,263)),
    ("posterior helix",              (166,177,297),  (161,163,299)),
    ("tragus",                       (150,225,309),  (140,221,320)),
    ("lobule",                       (148,227,356),  (140,226,373)),
)
