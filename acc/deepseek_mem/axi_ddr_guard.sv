// AXI128/ADDR64 admission and whole-burst write validation.
// One global transaction outstanding. No FPGA primitives or DRAM bypass.
module axi_ddr_guard #(
    parameter logic [63:0] BASE = 64'h0000000100000000,
    parameter logic [63:0] CAPACITY = 64'h08000000
)(
    input logic clk, rst, mem_ready,
    input logic s_aw_valid, output logic s_aw_ready,
    input logic [63:0] s_aw_addr, input logic [7:0] s_aw_len,
    input logic [2:0] s_aw_size, input logic [1:0] s_aw_burst,
    input logic [3:0] s_aw_id, input logic s_aw_lock,
    input logic s_w_valid, output logic s_w_ready,
    input logic [127:0] s_w_data, input logic [15:0] s_w_strb, input logic s_w_last,
    output logic s_b_valid, input logic s_b_ready,
    output logic [3:0] s_b_id, output logic [1:0] s_b_resp,
    input logic s_ar_valid, output logic s_ar_ready,
    input logic [63:0] s_ar_addr, input logic [7:0] s_ar_len,
    input logic [2:0] s_ar_size, input logic [1:0] s_ar_burst,
    input logic [3:0] s_ar_id, input logic s_ar_lock,
    output logic s_r_valid, input logic s_r_ready,
    output logic [127:0] s_r_data, output logic [1:0] s_r_resp,
    output logic [3:0] s_r_id, output logic s_r_last,
    output logic b_aw_valid, input logic b_aw_ready,
    output logic [63:0] b_aw_addr, output logic [7:0] b_aw_len,
    output logic [2:0] b_aw_size, output logic [1:0] b_aw_burst,
    output logic [3:0] b_aw_id, output logic b_aw_lock,
    output logic b_w_valid, input logic b_w_ready,
    output logic [127:0] b_w_data, output logic [15:0] b_w_strb, output logic b_w_last,
    input logic b_b_valid, output logic b_b_ready,
    input logic [3:0] b_b_id, input logic [1:0] b_b_resp,
    output logic b_ar_valid, input logic b_ar_ready,
    output logic [63:0] b_ar_addr, output logic [7:0] b_ar_len,
    output logic [2:0] b_ar_size, output logic [1:0] b_ar_burst,
    output logic [3:0] b_ar_id, output logic b_ar_lock,
    input logic b_r_valid, output logic b_r_ready,
    input logic [127:0] b_r_data, input logic [1:0] b_r_resp,
    input logic [3:0] b_r_id, input logic b_r_last,
    output logic [31:0] mon_aw_count, mon_ar_count, mon_w_count,
    output logic [31:0] mon_backend_w_stall
);
    typedef enum logic [3:0] {IDLE, COLLECT, CHECK, WRITE_A, WRITE_D, WRITE_B,
                             RESP_B, READ_A, READ_D, ERROR_R} state_t;
    state_t state;
    logic [63:0] addr;
    logic [7:0] length;
    logic [2:0] size;
    logic [3:0] id, response_id;
    logic [1:0] response;
    logic [8:0] w_count, expected;
    logic w_pre_last;
    logic [3:0] w_index;
    logic [7:0] r_index;
    logic [127:0] data_mem [0:15];
    logic [15:0] strb_mem [0:15];
    logic last_mem [0:15];
    logic payload_bad;

    function automatic logic [1:0] check_addr(
        input logic [63:0] a, input logic [7:0] len,
        input logic [2:0] sz, input logic [1:0] burst, input logic locked);
        logic [64:0] last_byte, byte_count;
        begin
            byte_count = ({57'd0,len} + 65'd1) << sz;
            last_byte = {1'b0,a} + byte_count - 65'd1;
            if(sz > 4) check_addr = 2;
            else if(last_byte[64] || a < BASE || last_byte >= ({1'b0,BASE}+{1'b0,CAPACITY}))
                check_addr = 3;
            else if(burst != 1 || locked || len > 15 ||
                    (a & ((64'd1 << sz)-1)) != 0 || last_byte[63:12] != a[63:12])
                check_addr = 2;
            else check_addr = 0;
        end
    endfunction

    function automatic logic [15:0] lanes(input logic [3:0] lane, input logic [2:0] sz);
        begin
            lanes = (16'hffff >> (32'd16-(32'd1 << sz))) << lane;
        end
    endfunction

    always_comb begin
        payload_bad = w_count != expected;
        for(integer i=0;i<16;i=i+1) begin
            if(i < expected && i < w_count) begin
                if(last_mem[i] != (i == {24'd0,length})) payload_bad = 1;
                if((strb_mem[i] & ~lanes(4'(addr)+(4'(i) << size),size)) != 0) payload_bad = 1;
            end
        end
        s_aw_ready = state==IDLE && mem_ready;
        s_ar_ready = state==IDLE && mem_ready && !s_aw_valid;
        s_w_ready = (state==IDLE && mem_ready && w_count<16 && !w_pre_last) ||
                    (state==COLLECT && w_count<expected);
        s_b_valid = state==RESP_B;
        s_b_id = response_id; s_b_resp = response;
        s_r_valid=0; s_r_data=0; s_r_resp=response; s_r_id=id; s_r_last=(r_index==length);
        b_aw_valid=state==WRITE_A; b_aw_addr=addr; b_aw_len=length; b_aw_size=size;
        b_aw_burst=1; b_aw_lock=0; b_aw_id=id;
        b_w_valid=state==WRITE_D; b_w_data=data_mem[w_index];
        b_w_strb=strb_mem[w_index]; b_w_last=last_mem[w_index];
        b_b_ready=state==WRITE_B;
        b_ar_valid=state==READ_A; b_ar_addr=addr; b_ar_len=length; b_ar_size=size;
        b_ar_burst=1; b_ar_lock=0; b_ar_id=id;
        b_r_ready=0;
        if(state==READ_D) begin
            s_r_valid=b_r_valid; s_r_data=b_r_data; s_r_resp=b_r_resp;
            s_r_id=b_r_id; s_r_last=b_r_last; b_r_ready=s_r_ready;
        end
        if(state==ERROR_R) s_r_valid=1;
    end

    always_ff @(posedge clk) begin
        if(rst) begin
            state<=IDLE; addr<=0; length<=0; size<=0; id<=0;
            response<=0; response_id<=0; expected<=0; w_count<=0; w_pre_last<=0;
            w_index<=0; r_index<=0;
            mon_aw_count<=0; mon_ar_count<=0; mon_w_count<=0; mon_backend_w_stall<=0;
        end else begin
            if(b_aw_valid && b_aw_ready) mon_aw_count<=mon_aw_count+1;
            if(b_ar_valid && b_ar_ready) mon_ar_count<=mon_ar_count+1;
            if(b_w_valid && b_w_ready) mon_w_count<=mon_w_count+1;
            if(b_w_valid && !b_w_ready) mon_backend_w_stall<=mon_backend_w_stall+1;
            if(s_w_valid && s_w_ready) begin
                if(w_count<16) begin
                    data_mem[w_count[3:0]]<=s_w_data;
                    strb_mem[w_count[3:0]]<=s_w_strb;
                    last_mem[w_count[3:0]]<=s_w_last;
                end
                w_count<=w_count+1;
                if(s_w_last) w_pre_last<=1;
            end
            case(state)
                IDLE: begin
                    if(s_aw_valid && s_aw_ready) begin
                        addr<=s_aw_addr; length<=s_aw_len; size<=s_aw_size; id<=s_aw_id;
                        expected<={1'b0,s_aw_len}+9'd1;
                        response<=check_addr(s_aw_addr,s_aw_len,s_aw_size,s_aw_burst,s_aw_lock);
                        response_id<=s_aw_id; state<=COLLECT;
                    end else if(s_ar_valid && s_ar_ready) begin
                        addr<=s_ar_addr; length<=s_ar_len; size<=s_ar_size; id<=s_ar_id; r_index<=0;
                        response<=check_addr(s_ar_addr,s_ar_len,s_ar_size,s_ar_burst,s_ar_lock);
                        if(check_addr(s_ar_addr,s_ar_len,s_ar_size,s_ar_burst,s_ar_lock)==0) state<=READ_A;
                        else state<=ERROR_R;
                    end
                end
                COLLECT: if(w_count>=expected) state<=CHECK;
                CHECK: begin
                    w_index<=0;
                    if(response!=0) state<=RESP_B;
                    else if(payload_bad) begin response<=2; state<=RESP_B; end
                    else state<=WRITE_A;
                end
                WRITE_A: if(b_aw_valid && b_aw_ready) state<=WRITE_D;
                WRITE_D: if(b_w_valid && b_w_ready) begin
                    if({4'd0,w_index}==length) state<=WRITE_B;
                    else w_index<=w_index+1;
                end
                WRITE_B: if(b_b_valid && b_b_ready) begin
                    response<=b_b_resp; response_id<=b_b_id; state<=RESP_B;
                end
                RESP_B: if(s_b_ready) begin state<=IDLE; w_count<=0; w_pre_last<=0; end
                READ_A: if(b_ar_valid && b_ar_ready) state<=READ_D;
                READ_D: if(s_r_valid && s_r_ready && s_r_last) state<=IDLE;
                ERROR_R: if(s_r_ready) begin
                    if(r_index==length) state<=IDLE;
                    else r_index<=r_index+1;
                end
                default: state<=IDLE;
            endcase
        end
    end
endmodule
