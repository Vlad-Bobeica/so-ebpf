## ./observer/observer.bpf.d
* kernel-side half that attaches functions to 3 tracepoints and writes to `syscall_start` and `stats` maps
* execution flow:
	- `on_syscall_enter` runs when a thread makes a syscall : if that thread belongs to the process we're interested in, it saves the timestamp of entry in the map for active threads (`syscall_start`)
	- `on_sys_exit` runs when a syscall returns : if the thread who made it belongs to the process we're interested in, it calculates the duration using the previous entry timestamp then logs that in the `stats` map
	- `on_thread_exit` runs when a thread stops : if it belongs to the process of interest, it cleans up any possible orphaned `syscall_start` entries - these can happen if a thread is killed before the syscall it made gets to finish (for example `exit_group` which never returns to user space)
