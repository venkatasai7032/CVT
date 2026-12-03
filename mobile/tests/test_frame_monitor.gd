extends SceneTree

var failures := 0
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	var monitor := FrameMonitor.new()
	check(monitor.summary().count == 0, "no data before first tick")
	monitor.record_tick(1000)
	monitor.record_tick(17000)
	monitor.record_tick(33000)
	monitor.record_tick(83000)
	var report := monitor.summary()
	check(report.count == 3, "interval count excludes first tick")
	check(is_equal_approx(report.fps, 3000000.0 / 82000.0), "aggregate fps uses total frame time")
	check(is_equal_approx(report.p95_ms, 50.0) and is_equal_approx(report.worst_ms, 50.0), "nearest rank p95 and max")
	check(report.slow == 1, "slow frames over thirty fps threshold")
	monitor.break_segment()
	monitor.record_tick(5000000)
	check(monitor.summary().count == 3, "pause interval excluded")
	monitor.record_tick(5010000)
	check(monitor.summary().count == 4, "new segment records subsequent frame")
	monitor.clear()
	monitor.record_tick(0)
	for n in range(1, 20):
		monitor.record_tick(n * 10000)
	monitor.record_tick(290000)
	report = monitor.summary()
	check(is_equal_approx(report.p95_ms, 10.0) and is_equal_approx(report.worst_ms, 100.0), "p95 nearest rank excludes one outlier in twenty")
	monitor.clear()
	monitor.record_tick(0)
	monitor.record_tick(100000)
	for n in range(1, 601):
		monitor.record_tick(100000 + n * 10000)
	check(monitor.summary().count == FrameMonitor.CAPACITY, "rolling storage is bounded")
	check(is_equal_approx(monitor.summary().fps, 100.0) and is_equal_approx(monitor.summary().worst_ms, 10.0), "rolling storage evicts oldest outlier")
	# Whole-session statistics must retain an old hitch even after it rolls out
	# of the 600-frame window, without growing the sample buffer.
	check(monitor.has_method("session_summary"), "session aggregate is available")
	if monitor.has_method("session_summary"):
		var session: Dictionary = monitor.call("session_summary")
		check(session.count == 601 and session.slow == 1, "session retains all interval counts and slow frames")
		check(is_equal_approx(session.worst_ms, 100.0), "session retains evicted maximum")
		check(is_equal_approx(session.fps, 601.0 * 1000000.0 / 6100000.0), "session fps is weighted by total time")
		check(is_equal_approx(session.elapsed_s, 6.1), "session elapsed time sums sampled intervals")
		monitor.break_segment()
		monitor.record_tick(20000000)
		check(monitor.call("session_summary").count == 601, "pause gap is not included in session")
		monitor.record_tick(20033334)
		session = monitor.call("session_summary")
		check(session.count == 602 and session.slow == 2, "post-resume interval joins session")
	monitor.record_tick(0)
	check(monitor.summary().count == FrameMonitor.CAPACITY, "nonmonotonic tick does not add a sample")
	monitor.clear()
	check(monitor.summary().count == 0, "clear resets samples")
	if monitor.has_method("session_summary"):
		check(monitor.call("session_summary").count == 0, "clear resets session aggregate")
	if failures == 0:
		print("VP_TEST_PASS:test_frame_monitor.gd")
		print("Frame monitor deterministic sampling tests passed (not hardware measurements).")
	quit(1 if failures else 0)
