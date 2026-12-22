// One check inside the widget's page (spec Sections 14.2 and 14.3). verify.py evaluates this
// expression with the parameters and the end time, and reads back the trace.
((params, until) => {
  const sim = window.sim;
  if (!sim || typeof sim !== "object") throw new Error("window.sim is missing");
  for (const op of ["play", "pause", "seek", "setParam", "getTrace", "reset", "duration"]) {
    if (typeof sim[op] !== "function") throw new Error(`window.sim.${op} is missing`);
  }
  sim.play();
  sim.pause();
  sim.reset();
  for (const [name, value] of Object.entries(params)) sim.setParam(name, value);
  const duration = Number(sim.duration());
  const end = until ?? duration;
  sim.seek(end);
  return { duration, end, trace: sim.getTrace() };
})
