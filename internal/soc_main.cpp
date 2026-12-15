#include <verilated.h>
#include <verilated_vcd_c.h>
#include "Vverification_top.h"
#include <cstdlib>

#define CLOCK_PERIOD 20         // 25 MHz -> 40 ns por ciclo
#define SIMULATION_CYCLES 4000  // Número total de ciclos de clock para simulação (default)
#define TARGET_ADDR 60          // Endereço que você quer monitorar
#define TARGET_DATA 5           // Valor que você quer monitorar

int main(int argc, char **argv, char **env) {
        int sim_cycles = SIMULATION_CYCLES;
        if (const char *cycles_env = std::getenv("SIMULATION_CYCLES")) {
            int parsed = std::atoi(cycles_env);
            if (parsed > 0) {
                sim_cycles = parsed;
            }
        }

        const bool trace_all_writes = std::getenv("TRACE_ALL_WRITES") != nullptr;
        const bool trace_all_transactions = std::getenv("TRACE_ALL_TRANSACTIONS") != nullptr;
        const bool trace_wb_edges = std::getenv("TRACE_WB_EDGES") != nullptr;
        // Directed reset stimulus for the T3 fixture. The reset starts on a
        // rising edge and is released on the low half-cycle before the next
        // active edge, so the captured pre-edge bus reflects deassertion.
        int test_reset_at_cycle = -1;
        int test_reset_rising_edges = 0;
        if (const char *at = std::getenv("TEST_RESET_AT_CYCLE")) {
            if (const char *length = std::getenv("TEST_RESET_RISING_EDGES")) {
                test_reset_at_cycle = std::atoi(at);
                test_reset_rising_edges = std::atoi(length);
                if (test_reset_at_cycle < 10 || test_reset_at_cycle % 2 != 0 ||
                    test_reset_rising_edges < 1) {
                    test_reset_at_cycle = -1;
                }
            }
        }

    Verilated::commandArgs(argc, argv);
    Vverification_top *top = new Vverification_top;
    
    VerilatedVcdC *trace = new VerilatedVcdC;
    Verilated::traceEverOn(true);
    
    top->trace(trace, 100);
    trace->set_time_unit("1ns");  // Define a resolução mínima de 1ns
    trace->open("build/top.vcd");
    
    
    // Inicializa sinais
    top->clk = 0;
    top->rst_n = 0;

    // Detecção de borda de subida (posedge): amostra os sinais do barramento
    // estáveis na borda ativa usando os valores pré-borda (salvos na iteração
    // anterior). Isso captura a requisição exatamente como apresentada na borda
    // de aceitação, mesmo quando o FSM sai desse estado na mesma borda.
    // A linha BUS legacy (5 campos, formato byte-para-byte original) é
    // mantida para compatibilidade com o parser legacy. Uma linha separada,
    // claramente nomeada ACCEPTED_EVENT, é emitida com identidade de porta,
    // WE, addr, SEL, dados de escrita/leitura e ciclo — usando valores
    // pré-borda — e serve para desambiguar a seleção de porta dividida
    // (ENABLE_SECOND_MEMORY). Ambas são apenas evidência de rastreamento:
    // não comprovam aceitação de protocolo, qualificação comportamental ou
    // conclusão. A linha de assinatura legacy (0x%08X,0x%08X,%d) e o
    // END_OF_SIM são mantidos inalterados para compatibilidade de smoke
    // detection.
    int prev_clk = 0;
    int saved_cyc = 0, saved_stb = 0, saved_we = 0, saved_ack = 0;
    unsigned int saved_addr = 0, saved_data_out = 0, saved_data_in = 0, saved_sel = 0;
    int saved_core_cyc = 0, saved_core_stb = 0, saved_core_we = 0, saved_core_ack = 0;
    unsigned int saved_core_addr = 0, saved_core_data_out = 0;
    unsigned int saved_core_data_in = 0, saved_core_sel = 0;

    // Reset
    int i = 0;
    for (i = 0; i < 10; i++) {
        top->clk = !top->clk;
        top->eval();
        trace->dump(i * CLOCK_PERIOD);
        Verilated::timeInc(CLOCK_PERIOD);

        // Salva os valores pós-avaliação para amostragem na próxima borda ativa.
        saved_cyc   = top->cyc;
        saved_stb   = top->stb;
        saved_we    = top->we;
        saved_ack   = top->ack;
        saved_addr  = top->addr;
        saved_data_out = top->data_out;
        saved_data_in  = top->data_in;
        saved_sel   = top->sel;
        saved_core_cyc = top->monitor_core_cyc;
        saved_core_stb = top->monitor_core_stb;
        saved_core_we = top->monitor_core_we;
        saved_core_ack = top->monitor_core_ack;
        saved_core_addr = top->monitor_core_addr;
        saved_core_sel = top->monitor_core_sel;
        saved_core_data_out = top->monitor_core_data_out;
        saved_core_data_in = top->monitor_core_data_in;
    }
    top->rst_n = 1;

    // Simulação
    for (; i < sim_cycles; i++) {
        if (i == test_reset_at_cycle) {
            top->rst_n = 0;
        }
        if (test_reset_at_cycle >= 10 &&
            i == test_reset_at_cycle + 2 * test_reset_rising_edges - 1) {
            top->rst_n = 1;
        }
        top->clk = !top->clk;
        top->eval();

        // DETERMINISTIC BUS TRACE EVIDENCE.
        // Emit one machine-readable legacy BUS line per accepted bus request:
        //   cyc && stb && ack, sampled on the active (posedge) clock edge using
        //   the pre-edge (stable) values captured at the previous half-cycle.
        // This captures the request present at the accepting edge even when the
        // FSM transitions out on the same edge (post-edge misattribution fix).
        // This is trace evidence only: it does not prove protocol acceptance,
        // behavioral qualification, or completion.
        if (prev_clk == 0 && top->clk == 1) {  // rising edge (posedge)
            const char *selected_port = top->monitor_data_mem_present ? "data_mem" : "core";
            if (trace_wb_edges) {
                // Opt-in pre-edge snapshot for every selected-port rising edge
                // in the simulation loop, including idle. Values are the saved
                // pre-edge state (sampled at the previous half-cycle) so a
                // master state transition at this edge cannot alter the
                // recorded transfer. rst_n is the harness input value at this
                // rising edge. Emitted only when TRACE_WB_EDGES is set; off by
                // default. Legacy BUS, ACCEPTED_EVENT, signature and
                // END_OF_SIM are unchanged.
                printf(
                    "WB_EDGE:%s,%d,%d,%d,%d,%d,0x%08X,0x%X,0x%08X,0x%08X,%d\n",
                    selected_port,
                    top->rst_n ? 1 : 0,
                    saved_cyc ? 1 : 0,
                    saved_stb ? 1 : 0,
                    saved_ack ? 1 : 0,
                    saved_we ? 1 : 0,
                    saved_addr,
                    saved_sel,
                    saved_data_out,
                    saved_data_in,
                    i
                );
                if (top->monitor_data_mem_present) {
                    printf(
                        "WB_EDGE:core,%d,%d,%d,%d,%d,0x%08X,0x%X,0x%08X,0x%08X,%d\n",
                        top->rst_n ? 1 : 0,
                        saved_core_cyc ? 1 : 0,
                        saved_core_stb ? 1 : 0,
                        saved_core_ack ? 1 : 0,
                        saved_core_we ? 1 : 0,
                        saved_core_addr,
                        saved_core_sel,
                        saved_core_data_out,
                        saved_core_data_in,
                        i
                    );
                }
            }
            if (top->rst_n && saved_cyc && saved_stb && saved_ack) {
                // Legacy BUS record (5 fields, byte-for-byte original format).
                printf(
                    "BUS:%c,0x%08X,0x%08X,0x%08X,%d\n",
                    saved_we ? 'W' : 'R',
                    saved_addr,
                    saved_data_out,
                    saved_data_in,
                    i
                );
                // Accepted-event record: port identity, WE, addr, SEL,
                // write/read data, cycle. Trace evidence only.
                printf(
                    "ACCEPTED_EVENT:%s,%c,0x%08X,0x%X,0x%08X,0x%08X,%d\n",
                    selected_port,
                    saved_we ? 'W' : 'R',
                    saved_addr,
                    saved_sel,
                    saved_data_out,
                    saved_data_in,
                    i
                );
            }
        }

        // Salva os valores pós-avaliação para amostragem na próxima borda ativa.
        saved_cyc   = top->cyc;
        saved_stb   = top->stb;
        saved_we    = top->we;
        saved_ack   = top->ack;
        saved_addr  = top->addr;
        saved_data_out = top->data_out;
        saved_data_in  = top->data_in;
        saved_sel   = top->sel;
        saved_core_cyc = top->monitor_core_cyc;
        saved_core_stb = top->monitor_core_stb;
        saved_core_we = top->monitor_core_we;
        saved_core_ack = top->monitor_core_ack;
        saved_core_addr = top->monitor_core_addr;
        saved_core_sel = top->monitor_core_sel;
        saved_core_data_out = top->monitor_core_data_out;
        saved_core_data_in = top->monitor_core_data_in;

        prev_clk = top->clk;

        if (top->cyc && top->stb && top->we) {
            if (trace_all_writes) {
                printf("WRITE:0x%08X,0x%08X,%d\n", top->addr, top->data_out, i);
            }
            if (top->addr == TARGET_ADDR) {
                printf("0x%08X,0x%08X,%d\n",
                            top->addr, top->data_out, i);
            }
        }

        trace->dump(i * CLOCK_PERIOD);
        Verilated::timeInc(CLOCK_PERIOD);
    }

    // Explicit end-of-simulation marker: emitted when the simulation loop
    // terminates with reset released (rst_n high), i.e. the sim got past reset
    // and ran to its fixed cycle bound. This proves loop termination /
    // end-of-simulation, not protocol completion or any handshake invariant.
    if (top->rst_n) {
        printf("END_OF_SIM,%d\n", i);
    }

    trace->close();
    delete top;
    delete trace;
    return 0;
}
