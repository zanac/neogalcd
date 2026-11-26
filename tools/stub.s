| Code added to NEOGAL for the Neo Geo CD (placed in free space of the fixed
| program by build.py, which fills in the fields marked "build.py").
|
| 1. start: the system ROM cannot load files into 0x110000-0x12FFFF (its
|    loading work area), so that part of the bank window is unpacked here from
|    an LZ4 block on the first call of USER, then USER runs as before.
| 2. remap: the CD has 4 MB of sprite memory (32768 tiles) where the cartridge
|    has 0x80000 tiles. The tiles a level uses are put in it 256 at a time
|    (a "page"); remap gives the place of a tile through the page table. Only
|    the tile number written in SCB1 changes: the CD ignores the high tile bits
|    of the attribute word. The t_* routines replace the game's writes of
|    tiles above 0x7FFF (build.py patches a jsr over each).

	.text
	.globl	start
start:
	movem.l	%d0-%d3/%a0-%a3,-(%sp)
	lea	0x110000,%a1
	move.l	check(%pc),%d0
	cmp.l	(%a1),%d0
	beq.s	done
	lea	blob(%pc),%a0
	move.l	%a0,%a2
	add.l	blob_len(%pc),%a2
seq:
	move.b	%d0,0x300001		| watchdog: unpacking takes several frames
	moveq	#0,%d0
	move.b	(%a0)+,%d0		| token
	move.l	%d0,%d1
	lsr.w	#4,%d1			| literals
	cmp.w	#15,%d1
	bne.s	lit
1:	moveq	#0,%d2
	move.b	(%a0)+,%d2
	add.l	%d2,%d1
	cmp.b	#255,%d2
	beq.s	1b
lit:	subq.l	#1,%d1
	bmi.s	2f
	move.b	(%a0)+,(%a1)+
	bra.s	lit
2:	cmp.l	%a2,%a0
	bhs.s	done
	moveq	#0,%d2
	move.b	(%a0)+,%d2
	moveq	#0,%d3
	move.b	(%a0)+,%d3
	lsl.w	#8,%d3
	or.w	%d3,%d2			| offset
	move.l	%a1,%a3
	sub.l	%d2,%a3
	and.w	#15,%d0			| match length - 4
	cmp.w	#15,%d0
	bne.s	3f
4:	moveq	#0,%d2
	move.b	(%a0)+,%d2
	add.l	%d2,%d0
	cmp.b	#255,%d2
	beq.s	4b
3:	addq.l	#3,%d0
5:	move.b	(%a3)+,(%a1)+
	subq.l	#1,%d0
	bpl.s	5b
	bra.s	seq
done:
	movem.l	(%sp)+,%d0-%d3/%a0-%a3
	move.l	user(%pc),-(%sp)
	rts

| d0.w tile (low 16 bits), d1.w attribute -> d0.w tile in the CD sprite memory
remap:
	move.w	%d2,-(%sp)
	move.w	%d1,%d2
	andi.w	#0x00f0,%d2
	lsl.w	#4,%d2			| tile bits 16-19 -> page bits 8-11
	move.b	%d0,-(%sp)		| tile bits 0-7
	lsr.w	#8,%d0
	or.w	%d0,%d2			| tile bits 8-15 -> page bits 0-7
	move.b	pagemap(%pc,%d2.w),%d0
	lsl.w	#8,%d0
	move.b	(%sp)+,%d0
	move.w	(%sp)+,%d2
	rts
pagemap:			| build.py: 4096 bytes, page -> place (0-127)
	.fill	4096,1,0

| 0x00B614: write d7 words from (a0) to VRAM d0, modulo d1 (tile/attribute
| pairs when in SCB1 with modulo 1)
t_copy:
	move.w	%d1,2(%a5)
	move.w	%d0,-2(%a5)
	cmp.w	#0x7000,%d0
	bcc.s	6f
	cmp.w	#1,%d1
	bne.s	6f
	movem.l	%d0-%d1,-(%sp)
	lsr.w	#1,%d7
	subq.w	#1,%d7
	bmi.s	8f
7:	move.w	(%a0)+,%d0
	move.w	(%a0)+,%d1
	bsr	remap
	move.w	%d0,(%a5)
	nop
	move.w	%d1,(%a5)
	dbf	%d7,7b
8:	movem.l	(%sp)+,%d0-%d1
	rts
6:	subq.w	#1,%d7
	bmi.s	9f
10:	move.w	(%a0)+,(%a5)
	dbf	%d7,10b
9:	rts

| 0x00BC80: move.w #0,(a5) / bra.s 0xBC96 (tile 0, attribute in d3)
t_bc80:
	movem.l	%d0-%d1,-(%sp)
	moveq	#0,%d0
	move.w	%d3,%d1
	bsr	remap
	move.w	%d0,(%a5)
	movem.l	(%sp)+,%d0-%d1
	addi.l	#0xbc96-0xbc86,(%sp)
	rts

| 0x00BC86: move.w d2,(a5) / addq.w #1,d2 / moveq #0,d0 (attribute in d3)
t_bc86:
	move.l	%d1,-(%sp)
	move.w	%d2,%d0
	move.w	%d3,%d1
	bsr	remap
	move.w	%d0,(%a5)
	move.l	(%sp)+,%d1
	addq.w	#1,%d2
	moveq	#0,%d0
	rts

| 0x00BDAE: move.w #0,(a5) / nop (attribute in d6, written next)
t_bdae:
	movem.l	%d0-%d1,-(%sp)
	moveq	#0,%d0
	move.w	%d6,%d1
	bsr	remap
	move.w	%d0,(%a5)
	movem.l	(%sp)+,%d0-%d1
	rts

| 0x201186: move.w (a0)+,(a5) / move.w (a0)+,(a5) / addq.l #2,a0
t_201186:
	movem.l	%d0-%d1,-(%sp)
	move.w	(%a0)+,%d0
	move.w	(%a0)+,%d1
	bsr	remap
	move.w	%d0,(%a5)
	nop
	move.w	%d1,(%a5)
	addq.l	#2,%a0
	movem.l	(%sp)+,%d0-%d1
	rts

| 0x201DAE: move.w (a2)+,(a5) / nop / move.w d5,(a5)
t_201dae:
	movem.l	%d0-%d1,-(%sp)
	move.w	(%a2)+,%d0
	move.w	%d5,%d1
	bsr	remap
	move.w	%d0,(%a5)
	nop
	move.w	%d1,(%a5)
	movem.l	(%sp)+,%d0-%d1
	rts

| 0x201DC6: move.w d7,(a5) / addq.w #1,d7 / move.w d5,(a5)
t_201dc6:
	movem.l	%d0-%d1,-(%sp)
	move.w	%d7,%d0
	move.w	%d5,%d1
	bsr	remap
	move.w	%d0,(%a5)
	nop
	move.w	%d1,(%a5)
	addq.w	#1,%d7
	movem.l	(%sp)+,%d0-%d1
	rts

| 0x202CE6, 0x202EDE: move.w d2,(a5) / nop / move.w d3,(a5)
t_d2d3:
	movem.l	%d0-%d1,-(%sp)
	move.w	%d2,%d0
	move.w	%d3,%d1
	bsr	remap
	move.w	%d0,(%a5)
	nop
	move.w	%d1,(%a5)
	movem.l	(%sp)+,%d0-%d1
	rts

| 0x203066: move.w (a2)+,(a5) / nop / move.w (a2)+,(a5)
t_203066:
	movem.l	%d0-%d1,-(%sp)
	move.w	(%a2)+,%d0
	move.w	(%a2)+,%d1
	bsr	remap
	move.w	%d0,(%a5)
	nop
	move.w	%d1,(%a5)
	movem.l	(%sp)+,%d0-%d1
	rts

| 0x00A4E0: move.w #0,(a5) / addq.w #1,d5 (level end picture, attribute in d3)
t_a4e0:
	movem.l	%d0-%d1,-(%sp)
	moveq	#0,%d0
	move.w	%d3,%d1
	bsr	remap
	move.w	%d0,(%a5)
	movem.l	(%sp)+,%d0-%d1
	addq.w	#1,%d5
	rts

| 0x00A5C0: move.w (a0)+,d1 / add.w d2,d1 / move.w d1,(a5) (level end picture,
| tiles only: modulo 2; its attributes have tile bits 16-19 = 7)
t_a5c0:
	move.w	%d0,-(%sp)
	move.w	(%a0)+,%d0
	add.w	%d2,%d0
	moveq	#0x70,%d1
	bsr	remap
	move.w	%d0,%d1
	move.w	%d1,(%a5)
	move.w	(%sp)+,%d0
	rts

	.even
blob_len: .long 0		| build.py
check:	.long 0			| build.py: first long of the unpacked data
user:	.long 0			| build.py: original USER entry
blob:
