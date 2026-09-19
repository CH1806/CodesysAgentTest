FUNCTION_BLOCK TEMP_AVERAGE
VAR_INPUT
    temp1 : REAL;     (* 第一个温度值 *)
    temp2 : REAL;     (* 第二个温度值 *)
    threshold : REAL; (* 报警阈值 *)
END_VAR

VAR_OUTPUT
    average : REAL;   (* 两个温度的平均值 *)
    alarm : BOOL;     (* 当 average 大于 threshold 时为 TRUE，否则为 FALSE *)
END_VAR

VAR
END_VAR

(* 计算两个输入的平均温度 *)
average := (temp1 + temp2) / 2.0;

(* 比较平均值与阈值，产生报警信号 *)
alarm := (average > threshold);

END_FUNCTION_BLOCK
