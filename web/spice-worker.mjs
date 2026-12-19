// ngspice compiled to WebAssembly (eecircuit-engine, MIT). One run at a time.
import { Simulation } from "./eecircuit-engine.mjs";
import { deckToEngine, resultToAsciiRaw } from "./spice-core.mjs";

const sim = new Simulation();
const started = sim.start();
let chain = Promise.resolve();

onmessage = (ev) => {
  const { job, deck } = ev.data;
  chain = chain.then(async () => {
    const result = { exit_code: 0, log: "", duration: 0 };
    try {
      await started;
      const e = deckToEngine(deck);
      const before = sim.getInfo().length;
      const errBefore = sim.getError().length;
      sim.setNetList(e.netlist);
      const t0 = performance.now();
      const r = await sim.runSim();
      result.duration = (performance.now() - t0) / 1000;
      result.log = "ngspice (WebAssembly) — commands: source input.cir; run; write\n" +
        `Netlist sent to the engine:\n${e.netlist}\n--- engine output ---\n` + sim.getInfo().slice(before);
      const errs = sim.getError().slice(errBefore);
      if (errs.length) result.log += "\n--- errors ---\n" + errs.join("\n");
      try {
        result.raw = resultToAsciiRaw(r, { ...e, title: deck.split("\n")[0] });
      } catch (err) {
        result.exit_code = 1;
        result.log += "\n" + String(err.message || err);
      }
    } catch (err) {
      result.exit_code = null;
      result.error = "ngspice (WebAssembly) failed: " + String(err && err.message || err);
    }
    postMessage({ job, result });
  });
};
