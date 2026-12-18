COPY "public"."omop_relationship" (struct_id, snomed_conceptid, relationship_name, concept_name) FROM stdin;
1	100	indication	Alpha
1	100	Indication	Alpha alias
2	200	indication	Beta
3	300	indication	Gamma
4	400	indication	Delta old
5	500	off_label_use	Echo
\N	100	indication	Unknown drug
1	0	indication	Unknown disease
\.
