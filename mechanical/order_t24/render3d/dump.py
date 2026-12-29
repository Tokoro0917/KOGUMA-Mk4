import sys, json, base64, numpy as np, cadquery as cq
sys.path.insert(0,'mechanical/order_t24')
import importlib.util
H='mechanical/order_t24/'
PARTS=[('01_frame_t24v10.step',(0.22,0.22,0.24),False,0.08),
('02_motor_mount_R_t24v16.step',(1.0,0.55,0.15),False,0.02),
('03_motor_mount_L_t24v16.step',(1.0,0.55,0.15),False,0.02),
('04_fan_mount_t24v4.step',(0.88,0.88,0.84),False,0.03),
('05_wheel_t24v10.step',(0.93,0.93,0.91),True,0.03),
('06_sensor_holder_v6.step',(0.3,0.3,0.3),False,0.05),
('07_main_pcb_t24v12.step',(0.08,0.42,0.2),False,0.05),
('08_encoder_board_R_t24.step',(0.12,0.5,0.28),True,0.02),
('09_purchased_and_other_parts.step',(0.62,0.62,0.68),False,0.05),
('10_motor_R_NFP-D8620.step',(0.78,0.78,0.8),True,0.03),
('11_pinion_13T_R.step',(0.85,0.72,0.35),True,0.02),
('12_tire_R.step',(0.1,0.1,0.1),True,0.03),
('13_impeller_t24v6.step',(0.92,0.92,0.92),False,0.03),
('14_skirt_t24v4.step',(0.45,0.45,0.5),False,0.05)]
out=[]
for name,rgb,mirror,tol in PARTS:
    s=cq.importers.importStep(H+name).val()
    v,f=s.tessellate(tol,0.2)
    v=np.array([[p.x,p.y,p.z] for p in v],dtype=np.float32); t=v[np.array(f)]
    arrs=[t]
    if mirror:
        tm=t.copy(); tm[:,:,1]*=-1; tm=tm[:,::-1,:]; arrs.append(tm)
    for a in arrs:
        out.append(dict(name=name,color=rgb,pos=base64.b64encode(np.ascontiguousarray(a,dtype=np.float32).tobytes()).decode()))
    print(name,len(t),file=sys.stderr)
json.dump(out,open('mechanical/order_t24/render3d/parts.json','w'))
