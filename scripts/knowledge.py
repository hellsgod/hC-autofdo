# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline reading guide. Symbol explanations never determine measured attribution."""

# The second sentence describes a possible use, never an inferred cause.
AREAS = {
    'Scheduler': ('Chooses which runnable tasks get CPU time and where they run.', 'Compiling in the background while switching applications.'),
    'Memory Management': ('Manages physical memory and the virtual addresses that programs use.', 'Opening a large project or releasing memory when a browser closes.'),
    'CPU Idle': ('Chooses and enters a resting state when a CPU has nothing ready to run.', 'Waiting between input events or frames. A high weight does not mean long idle time.'),
    'CPU Frequency': ('Coordinates processor performance levels with drivers and policy.', 'Raising the requested performance level during a burst of work.'),
    'Filesystems / VFS': ('Provides common operations for accessing files across filesystems.', 'Looking up a path or reading a document.'),
    'Ext4': ('Implements the ext4 filesystem and its storage metadata.', 'Allocating space for a file on an ext4 volume.'),
    'Btrfs': ('Implements a copy-on-write filesystem with checksums and optional compression.', 'Updating a file on a Btrfs volume.'),
    'Graphics': ('Connects applications and the display system to graphics hardware through kernel drivers.', 'Submitting rendering work or updating the display. This is not a GPU load meter.'),
    'Networking': ('Moves data between sockets, protocols and network devices.', 'Fetching a web page, including from a local server.'),
    'Block I/O': ('Queues and dispatches requests to block storage devices.', 'Reading data from an SSD when it is not cached.'),
    'x86 Architecture': ('Handles tasks specific to x86 processors and their system interfaces.', 'Entering the kernel from a 64-bit program.'),
    'Architecture / Other': ('Implements processor-specific operations outside the named architecture groups.', 'Handling an exception on a particular CPU architecture.'),
    'Timekeeping / Timers': ('Tracks time and arranges for events to happen at a deadline.', 'Waking a program after a timed wait.'),
    'System Call Entry': ('Handles transitions between user programs and kernel code.', 'Entering or returning from a request to read data.'),
    'Locking': ('Coordinates access to shared kernel objects.', 'Several threads updating the same data structure.'),
    'Futex': ('Helps user programs put threads to sleep and wake them during synchronisation.', 'Waiting for a lock held by another thread.'),
    'RCU': ('Lets readers safely use shared data while updates defer cleanup until earlier readers finish.', 'Looking up objects that another CPU may be replacing.'),
    'Control Groups': ('Groups processes for resource accounting and control.', 'Tracking the memory use of a service.'),
    'Performance Events': ('Manages performance counters and sampling sessions.', 'Collecting the observations used for profiling itself.'),
    'BPF': ('Supports verified programs that run at selected kernel hooks.', 'Filtering events for a tracing tool.'),
    'Compression': ('Encodes data in less space or restores its original content.', 'Compressing filesystem data or swapped memory. The source alone cannot distinguish them.'),
    'Cryptography': ('Provides kernel routines for operations such as encryption and hashing.', 'Reading data from an encrypted volume.'),
    'Data Structures': ('Stores and retrieves kernel objects using indexes, ranges and trees.', 'Finding which memory area contains a virtual address.'),
    'Bit Operations': ('Works with individual bits and compact sets of flags.', 'Finding a CPU in a set of eligible processors.'),
    'String Operations': ('Handles text and byte sequences.', 'Copying a name or checking its length.'),
    'Drivers / Other': ('Groups device driver code outside the more specific categories.', 'Communicating with an input device.'),
    'Kernel Headers': ('Groups code attributed to header files, often shared inline helpers.', 'A small helper compiled into several parts of the kernel.'),
    'Kernel Core / Other': ('Collects core kernel code without a narrower source category.', 'Handling process or resource management. Check the file for more context.'),
    'Kernel Library / Other': ('Contains reusable helpers outside the named library groups.', 'Sorting a list of kernel objects.'),
    'Initialization': ('Sets up kernel facilities during startup.', 'Preparing system resources as the kernel starts.'),
    'Certificates': ('Handles certificates and trust material used by the kernel.', 'Loading trusted certificates.'),
    'Security': ('Applies access controls and security policy.', 'Checking whether a program may access a file.'),
    'Sound': ('Connects audio software to the kernel audio subsystem and hardware.', 'Feeding an audio device during playback.'),
    'Virtualization': ('Provides support for running virtual machines.', 'Handling a guest operation that needs the host.'),
    'Interprocess Communication': ('Allows separate processes to exchange information and coordinate.', 'Passing messages through a shared queue.'),
    'io_uring': ('Lets programs submit operations and receive completions through shared queues.', 'Submitting several file reads together.'),
    'Rust': ('Groups kernel support code located in the Rust source tree.', 'Calling a shared Rust abstraction. Language alone does not identify the activity.'),
    'Ambiguous': ('The same symbol name points to more than one subsystem.', 'The weight stays visible here because choosing a single subsystem would be misleading.'),
    'Unclassified': ('The recorded symbol or its source location could not be resolved reliably.', 'Its weight still counts towards the profile total. This does not imply missing samples.'),
}

# Source references describe the general implementation, not a path inferred for a run.
FUNCTIONS = {}
def source(path, example, entries):
    for name, description in entries.items():
        if name in FUNCTIONS:
            raise ValueError(name)
        FUNCTIONS[name] = (description, example, path)


source('kernel/sched/fair.c', 'A background build and an interactive application compete for CPU time.', {
    'update_load_avg':'Refreshes estimates of recent CPU demand for a task or group and its scheduling queue.',
    'sched_balance_rq':'Looks for work that could move from a busy CPU to help balance CPU queues.',
    'reweight_entity':'Changes a task or group’s relative scheduling weight while accounting for work already done.',
    '__dequeue_task':'Removes a task from fair scheduling queues, for example when it goes to sleep.',
    'enqueue_task_fair':'Adds a task to the fair scheduler’s queues so it can compete for CPU time.',
    'update_cfs_rq_load_avg':'Refreshes the recent load of a fair scheduling queue, including changes from removed tasks.',
    '__sched_balance_update_blocked_averages':'Updates estimates that gradually fade as tasks spend time blocked.',
    'set_next_task_fair':'Prepares a selected fair-scheduled task and its scheduling hierarchy to run.',
    'sched_balance_domains':'Checks groups of CPUs for opportunities to redistribute work.',
    'update_curr':'Accounts for CPU time used by the currently running scheduling entity.',
    'update_se':'Accounts for elapsed execution time since a scheduling entity last started running or was updated.',
    'task_tick_fair':'Performs periodic accounting and scheduling checks for a running task.',
    'put_prev_task_fair':'Updates the task that is leaving the CPU and its place in the scheduling hierarchy.',
    'sched_balance_trigger':'Checks whether it is time to request a CPU load-balancing pass.',
    'pick_task_fair':'Chooses a candidate from the fair scheduler’s runnable tasks.',
    'select_task_rq_fair':'Selects a CPU queue for a task, for instance as it wakes up.',
})
source('kernel/sched/pelt.c','A task alternates between short bursts of work and waiting for data.',{
    '__update_load_avg_se':'Updates a decaying history of runnable time and CPU use for a task or task group.',
    '__update_load_avg_cfs_rq':'Maintains a recent history of work and CPU use across a fair scheduling queue.',
    'update_irq_load_avg':'Estimates how much recent CPU capacity was used by interrupt handling.',
})
source('kernel/sched/psi.c','A program waits for CPU time, memory or I/O while the machine is busy.',{
    'psi_group_change':'Updates resource pressure accounting when tasks change state in a group.',
    'psi_task_switch':'Updates pressure tracking as one task stops running and another takes over.',
    'psi_account_irqtime':'Accounts for interrupt time in the kernel’s resource pressure tracking.',
})
source('kernel/sched/core.c','One thread waits for data and another can run.',{
    '__schedule':'Runs the central scheduling decision and switches tasks if the selected task differs.',
    '__pick_next_task':'Consults scheduling classes to choose what should run next on this CPU.',
})
source('kernel/sched/cputime.c','A device interrupt pauses application work.',{'irqtime_account_irq':'Tracks CPU time spent handling interrupts.'})
source('kernel/sched/idle.c','A processor has no runnable task available.',{'do_idle':'Runs the CPU idle loop until work needs to be scheduled.'})
source('drivers/cpuidle/cpuidle.c','A CPU waits between short bursts of activity.',{'cpuidle_enter_state':'Asks the idle driver to enter a selected state and accounts for the result.'})
source('drivers/cpuidle/poll_state.c','The CPU expects work to arrive very soon.',{'poll_idle':'Checks repeatedly for new work during a bounded shallow idle period.'})
source('mm/memory.c','A program touches newly allocated memory or releases a mapped region.',{
    'handle_mm_fault':'Handles memory accesses that need help from the kernel. Such a page fault can be a routine part of allocating memory.',
    '__zap_vma_range':'Clears page table mappings for a range of virtual addresses.',
    'do_pte_missing':'Handles a page fault where the page table has no mapping yet.',
})
source('mm/page_alloc.c','A program grows its working set or releases a large amount of memory.',{
    '__rmqueue_pcplist':'Takes a free page from a CPU-local list, refilling the list when necessary.',
    'get_page_from_freelist':'Searches suitable memory zones for pages that satisfy an allocation request.',
    '__free_one_page':'Returns a block of pages to the allocator and combines neighbouring free blocks when possible.',
    '__alloc_frozen_pages_noprof':'Requests pages with the initial reference count left for the caller to establish.',
    'free_unref_folios':'Returns a batch of unreferenced groups of memory pages to the allocator.',
})
source('mm/slub.c','The kernel finishes using temporary objects such as file-related bookkeeping.',{
    'kfree':'Releases an object previously allocated from kernel memory.',
    'kmem_cache_free':'Returns an object to a kernel allocator cache for reuse.',
})
source('mm/memcontrol.c','Memory is charged to a service or process group.',{
    '__mod_memcg_lruvec_state':'Adjusts memory statistics for a memory control group on a memory node.',
    '__memcg_slab_post_alloc_hook':'Associates newly allocated kernel objects with memory control group accounting.',
})
source('mm/filemap.c','An application reads a memory-mapped file.',{'filemap_map_pages':'Maps nearby cached file pages to reduce the need for additional page faults.'})
source('fs/namei.c','A file manager opens a nested directory.',{'link_path_walk':'Resolves the directory components of a pathname.'})
source('fs/select.c','A browser waits for input or data from several sources.',{'do_sys_poll':'Checks a list of file descriptors for requested events and can wait for them.'})
source('fs/read_write.c','A program reads a document or saves changes.',{
    'vfs_read':'Checks a read request and passes it to the file’s read implementation.',
    'vfs_write':'Checks a write request and passes it to the file’s write implementation.',
    'ksys_write':'Looks up an open file by its descriptor and routes the write through the filesystem interface.',
})
source('fs/eventfd.c','One thread signals another through a shared event descriptor.',{'eventfd_write':'Adds to an event counter and can wake a waiting reader.'})
source('arch/x86/entry/syscall_64.c','A 64-bit application asks the kernel for a service.',{
    'do_syscall_64':'Handles entry, dispatch and return checks for a system call on x86-64.',
    'x64_sys_call':'Dispatches a native 64-bit system call number to its handler.',
})
source('lib/find_bit.c','The scheduler searches a set of CPUs represented by bits.',{
    '_find_next_bit':'Finds the next set bit in a bitmap starting at a given position.',
    '_find_next_and_bit':'Finds the next position set in both of two bitmaps.',
})
source('lib/maple_tree.c','The kernel looks up a mapped address range.',{
    'mtree_range_walk':'Walks a Maple Tree to find a range containing an index.',
    'mt_find':'Finds the next stored entry from a starting index up to a limit.',
})
source('lib/xarray.c','The kernel looks up or updates pages cached for a file.',{
    'xas_load':'Looks up the entry at the current position in an indexed kernel collection.',
    'xas_store':'Stores or replaces an entry in an indexed collection and can remove it by storing an empty value.',
    'xas_find':'Searches for the next present entry up to an index limit.',
})
source('lib/radix-tree.c','An indexed kernel object is requested by number.',{'radix_tree_lookup':'Looks up the object stored at a given index in a radix tree.'})
source('lib/sort.c','A kernel component needs items in a defined order.',{'__sort_r':'Sorts elements using a comparison routine supplied by the caller.'})
source('lib/percpu_counter.c','Many CPUs update a shared resource count.',{'percpu_counter_add_batch':'Accumulates small changes on each CPU before updating a shared counter.'})
source('lib/random32.c','Kernel code needs a repeatable sequence from a saved state.',{'prandom_u32_state':'Generates the next 32-bit pseudo-random value from a caller-provided state.'})
source('kernel/time/hrtimer.c','A precise deadline expires during media playback.',{
    'hrtimer_interrupt':'Handles a high-resolution timer interrupt and arranges the next deadline.',
    '__hrtimer_run_queues':'Processes high-resolution timer queues and runs callbacks that are due.',
})
source('kernel/time/clockevents.c','A sleeping task needs to wake at a deadline.',{'clockevents_program_event':'Programs a clock event device to signal the next deadline.'})
source('kernel/time/timer.c','A CPU checks how long it can stay idle.',{'__get_next_timer_interrupt':'Finds the next timer deadline relevant to scheduling a wake-up.'})
source('kernel/rcu/tree.c','The kernel checks whether earlier readers of shared data have finished.',{'rcu_sched_clock_irq':'Updates RCU bookkeeping on a scheduling clock interrupt.'})
source('kernel/entry/common.c','A device interrupt has finished.',{'irqentry_exit':'Handles checks required when leaving interrupt or exception context.'})
source('kernel/sys.c','A system monitor requests a memory and uptime summary.',{'do_sysinfo':'Collects uptime, load, memory and process information for a system information request.'})

# Reference versions describe the supplied patches, not the recorded kernel.
PROJECTS = {
    'NAP project': dict(name='NAP', version='0.7.1',
        question='How deeply should a CPU rest?',
        description='NAP uses earlier wake-ups to estimate when work might arrive. It weighs the energy saved by a deeper rest against the delay of waking up.',
        caveat='NAP registers scheduler callbacks during initialisation. Seeing nap_switch, nap_waking or nap_migrate alone cannot tell you which idle governor was selected.'),
    'BORE project': dict(name='BORE', version='7.0.4',
        question='How does the scheduler treat short bursts of work?',
        description='BORE tracks how long a task runs between pauses. It can reduce the scheduling weight of long-running tasks so that short tasks, such as handling input, get a chance to run sooner.',
        caveat='A scheduling weight affects how CPU time is shared. Profile weight describes the recorded code. A function’s share tells you neither the penalty nor the response time.'),
    'LRU_CAST project': dict(name='LRU_CAST', version='0.2.8',
        question='Which data should stay in memory?',
        description='LRU_CAST tracks signs of recent and repeated use. This helps the kernel choose what to keep when it needs to make space, for example during a large build.',
        caveat='Tracking memory use can happen before memory runs low. These names alone do not show that the system ran out of memory or used swap.'),
}

LEGACY = ('nap_fpu_select', 'nap_forward', 'nap_avx2_forward', 'nap_avx512_forward')
source('NAP project','A CPU has finished its work and must decide how deeply to rest.',{
    'nap_select':'Chooses an idle state for this CPU, taking expected wake-ups and limits on wake-up delay into account.',
    'nap_reflect':'Records what happened when the CPU woke up, including how long it rested. This feedback helps guide future choices.',
    'nap_fpu_select':'An earlier NAP routine that uses floating-point calculations to help choose a rest state.',
    'nap_forward':'An earlier prediction step that uses the model to estimate upcoming activity.',
    **{'nap_'+isa+'_forward':'An earlier '+title+' prediction step in the idle model.' for isa,title in [('avx2','AVX2'),('avx512','AVX-512')]},
})
for isa,title in [('scalar','scalar'),('sse2','SSE2'),('avx2','AVX2'),('avx512','AVX-512')]:
    source('NAP project','A CPU often wakes up at similar intervals while playing audio.',{
        'nap_'+isa+'_plan':'Compares the costs of possible rest choices using predicted wake-ups. This is the '+title+' implementation.',
        'nap_'+isa+'_learn':'Uses a completed idle period to update predictions about future wake-ups. This is the '+title+' implementation.',
    })
source('NAP project','A background task becomes ready while a CPU is resting.',{
    'nap_switch':'Observes a switch from idle to a task and can measure the delay between leaving idle and running that task.',
    'nap_waking':'Notes when a task is asked to wake up, before the scheduler has settled on the CPU that will run it.',
    'nap_migrate':'Moves a wake-up timestamp when the scheduler sends a waking task to a different CPU.',
})
source('BORE project','A background build shares a CPU with an application that wakes briefly to respond to input.',{
    'update_curr_bore':'Adds CPU time to the current uninterrupted stretch of work and checks whether its scheduling penalty should increase.',
    'restart_burst_bore':'Blends the latest penalty with the previous one, then starts counting a new stretch of CPU work.',
    'restart_burst_rescale_deadline_bore':'Starts a new burst and adjusts the remaining virtual deadline if the task’s effective priority improves.',
    'task_fork_bore':'Sets up the scheduling history a new process or thread can inherit from related tasks.',
    'bore_credit_ns':'Calculates a limited scheduling credit from the time a task spent asleep.',
    'bore_note_sleep':'Records when a task goes to sleep so that its wake-up credit can be calculated later.',
})
source('kernel/sched/fair.c','A running task’s priority changes.',{
    'reweight_task_fair':'Updates the task’s share of CPU time and keeps the scheduler’s accounting consistent. BORE can also call this standard scheduler function.',
})

# Project reference: 7.3-rc7-lru_cast-v0.2.8. This does not identify the recorded build.
source('LRU_CAST project','A build reads many files. The kernel tracks which parts of memory are used again to help decide what to keep.',{
    'lru_cast_enter':'Records the first use of a new block of memory (a folio) and marks it to avoid counting that access twice.',
    '__lru_cast_add_folio':'Places a block of memory on the active or inactive list that LRU_CAST uses to decide what to keep.',
    'lru_cast_hook_read':'Passes selected signs of memory use to the part of LRU_CAST that adjusts its policy.',
    'lru_cast_walk_pmd':'Scans a section of the tables that map program addresses to memory, looking for signs of recent use.',
    'lru_cast_walk_take':'Checks and clears a recent-access flag when eligible, so LRU_CAST can record the use and detect a later access.',
})
source('mm/swap.c','A compiler finishes and releases memory.',{
    'folios_put_refs':'Drops references to a batch of memory blocks (folios). Blocks with no users left can be freed.',
    '__page_cache_release':'Removes a memory block from the lists used to decide which memory to reclaim before the block is freed.',
})
source('arch/x86/mm/fault.c','An application touches newly allocated memory for the first time.',{
    'do_user_addr_fault':'Handles access to a user-space address that the CPU could not complete. This can be a normal step in making memory available.',
})
source('mm/filemap.c','A program accesses a file mapped into memory.',{
    'next_uptodate_folio':'Finds the next suitable block of file data already available in memory, so it can be mapped without another read from storage.',
})
source('mm/swap_state.c','An application releases a large region of memory.',{
    'free_pages_and_swap_cache':'Releases references to pages and tries to remove eligible entries from the swap cache. Its presence alone does not show that data was written to disk.',
})
source('mm/memcontrol.c','Several build processes share a memory budget.',{
    'try_charge_memcg':'Checks whether a group of processes can account for more memory within its limits and may try to reclaim memory to make room.',
    'charge_memcg':'Accounts for a block of memory against the group of processes responsible for it.',
    'mod_lruvec_state':'Updates memory statistics for a process group on a particular part of the machine’s memory system.',
})
source('mm/mmu_gather.c','A program closes a large file mapped into memory.',{
    '__tlb_remove_folio_pages_size':'Queues memory for release once CPUs can no longer use outdated address mappings.',
})
source('kernel/cgroup/rstat.c','An application changes the resources used by its group.',{
    '__css_rstat_updated':'Flags a change in a process group’s resource statistics so the kernel can add it to the totals later.',
})
source('drivers/cpuidle/governors/teo.c','A CPU waits for the next timer or input event.',{
    'teo_select':'Chooses a CPU rest state using upcoming timers, past wake-ups and limits on wake-up delay.',
})
source('kernel/sched/fair.c','A task’s share of CPU time changes.',{
    'reweight_eevdf':'Adjusts the scheduler’s accounting when a task’s weight changes, taking into account CPU time it was already owed or had used in advance.',
})
source('arch/x86/kernel/tsc.c','The scheduler needs a timestamp when switching tasks.',{
    'sched_clock':'Provides a fast timestamp used to track short intervals such as how long a task has run.',
})
source('kernel/sched/core.c','Several runnable tasks share a busy CPU.',{
    'sched_tick':'Runs periodic scheduling work, including updating CPU time and checking whether another task should run.',
})
source('lib/zstd/decompress/zstd_decompress_block.c','The kernel reads data stored with Zstandard compression.',{
    'ZSTD_decompressSequences':'Reconstructs data by combining literal bytes with copies of previously decoded byte sequences.',
})
source('fs/ext4/inode.c','A build writes part of a file on an Ext4 filesystem.',{
    'ext4_block_write_begin':'Prepares file blocks for a buffered write, preserving existing data outside the area being changed.',
})
source('fs/ext4/extents_status.c','A program reads or changes a section of an Ext4 file.',{
    'ext4_es_lookup_extent':'Checks cached information about a range of file blocks, for example whether storage has been assigned to them.',
})
source('lib/maple_tree.c','The kernel looks up the memory region containing a program address.',{
    'mas_walk':'Looks up the entry covering a given position in a Maple Tree, a structure that stores ranges of values.',
})
source('mm/mempolicy.c','A program needs memory for a new part of its address space.',{
    'vma_alloc_folio_noprof':'Allocates a block of memory for a virtual address range, respecting rules about which memory to use.',
})
source('mm/page_alloc.c','A process gives memory back to the system.',{
    '__free_frozen_pages':'Returns pages whose reference count has already reached zero to the memory allocator for reuse.',
})
