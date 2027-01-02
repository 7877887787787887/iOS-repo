// Appended to the ARM64 math test after the real composer implementation.
#define H4_TEST_HOME
#include <cmath>
#include <limits>
#include <chrono>

static void check_home() {
    HomePainter paint{};
    assert(!paint.Setup(-1,0,2160,2400));
    assert(!paint.Setup(0,0,2161,2400));
    assert(!paint.Setup(0,0,2160,2401));
    assert(!paint.Setup(0,0,0,2400));
    assert(!paint.Setup(0,0,2160,std::numeric_limits<float>::quiet_NaN()));
    std::vector<uint8_t> wall(kWallHeight*kWallStride,0xfe);
    std::vector<uint8_t> app(kH*kStride), status(48*kStride), taskbar(268*kStride);
    std::vector<uint8_t> out(kH*kStride+128,0xcd);
    for(unsigned y=0;y<kWallHeight;y++) for(unsigned x=0;x<kWallWidth;x++) {
        auto* px = wall.data()+y*kWallStride+4*x;
        for(unsigned c=0;c<3;c++) px[c] = (x*73+y*157+c*23)%256;
        px[3] = 255;
    }
    for(auto *b : {&app,&status,&taskbar}) {
        for(unsigned i=0;i<b->size();i+=4) {
            const unsigned a = ((i/4)*13 + (b==&app ? 0 : 81))%256;
            (*b)[i+3] = a;
            for(unsigned c=0;c<3;c++) (*b)[i+c] = (i*29+c*67)%(a+1);
        }
    }
    const float cases[][4] = {{0,0,2160,2400}, {91.25f, 1.5f, 1932.7f, 2396.2f},
                              {2159,2399,2160,2400}, {0,0,1,1}};
    for(auto& s : cases) {
        assert(paint.Setup(s[0],s[1],s[2],s[3]));
        const auto start=std::chrono::steady_clock::now();
        paint.Draw(out.data()+64,wall.data(),app.data(),status.data(),taskbar.data());
        const auto elapsed=std::chrono::steady_clock::now()-start;
        int worst=0;
        for(unsigned y=0;y<kH;y++) {
            const double sy=std::clamp(s[1]+(y+.5)*(s[3]-s[1])/kH-.5,0.,2399.);
            unsigned iy=std::min(2398U,unsigned(sy));
            const uint8_t* bar = y<48 ? status.data()+y*kStride :
                                 y>=1780 ? taskbar.data()+(y-1780)*kStride : nullptr;
            for(unsigned x=0;x<kW;x++) {
                const double sx=std::clamp(s[0]+(x+.5)*(s[2]-s[0])/kW-.5,0.,2159.);
                unsigned ix=std::min(2158U,unsigned(sx));
                auto* p=wall.data()+kWallStride*iy+4*ix;
                const unsigned off=y*kStride+4*x;
                for(unsigned c=0;c<3;c++) {
                    auto lerp = [](double u,double v,double t){return u+(v-u)*t;};
                    auto blend = [c](const uint8_t *src,double bg){
                        return src[c]+bg*(255-src[3])/255.;
                    };
                    const auto *q=p+kWallStride;
                    double pix=lerp(lerp(p[c],p[4+c],sx-ix),lerp(q[c],q[4+c],sx-ix),sy-iy);
                    pix=blend(app.data()+off,pix);
                    if(bar) pix=blend(bar+4*x,pix);
                    worst=std::max(worst,std::abs(int(std::lround(pix))-out[64+off+2-c]));
                }
                assert(out[64+off+3]==255);
            }
        }
        assert(worst<=3);
        for(unsigned i=0;i<64;i++) assert(out[i]==0xcd && out[out.size()-1-i]==0xcd);
        printf("PASS full panel, maximum channel error %d, draw %.3f ms\n",worst,
               std::chrono::duration<double,std::milli>(elapsed).count());
    }
#ifdef H4_TEST_TRANSITIONS
    // Use distinct patterns so swapping the foreground and status bar is visible.
    std::vector<uint8_t> fg(kH*kStride);
    for (unsigned i=0;i<fg.size();i+=4) {
        unsigned a = ((i/4)*59+33)%256;
        fg[i+3] = a;
        for (unsigned c=0;c<3;c++) fg[i+c]=(i*31+c*97)%(a+1);
    }
    assert(paint.Setup(0,0,kW,kH));
    for (unsigned mode=0;mode<6;mode++) {
        bool has_wall = mode>=4, status_first = mode==1 || mode==3;
        unsigned height = mode==4 ? 0 : mode<2 ? 234 : 268;
        if (has_wall) {
            paint.Draw(out.data()+64,wall.data(),app.data(),status.data(),
                       height ? taskbar.data() : nullptr, mode==5 ? fg.data() : nullptr);
        } else {
            OverlayPanel(out.data()+64,app.data(),fg.data(),status.data(),taskbar.data(),
                         height,status_first);
        }
        for (unsigned y=0;y<kH;y++) for(unsigned x=0;x<kW;x++) {
            unsigned off=y*kStride+4*x;
            for (unsigned c=0;c<3;c++) {
                auto over=[c](const uint8_t *p,unsigned bg) {
                    return p[c]+(bg*(255-p[3])+127)/255;
                };
                unsigned value=app[off+c];
                if (has_wall) value=over(app.data()+off, wall[y*kWallStride+4*x+c]);
                if (y<48 && status_first) value=over(status.data()+off,value);
                if (mode!=4) value=over(fg.data()+off,value);
                if (y<48 && !status_first) value=over(status.data()+off,value);
                if (y>=kH-height) value=over(taskbar.data()+(off-(kH-height)*kStride),value);
                assert(out[64+off+2-c]==value);
            }
            assert(out[64+off+3]==255);
        }
        for (unsigned i=0;i<64;i++) assert(out[i]==0xcd && out[out.size()-1-i]==0xcd);
    }
    puts("PASS six full panels, overlay order, both taskbar heights, wallpaper with and without taskbar");
#ifdef H4_TEST_LAUNCH
    for (unsigned opacity : {0u, 1u, 64u, 127u, 192u, 254u, 255u}) {
        const bool first = opacity & 1;
        const unsigned height = first ? 234 : 268;
        std::fill(out.begin(),out.end(),0xcd);
        OverlayPanel(out.data()+64,app.data(),fg.data(),status.data(),taskbar.data(),
                     height,first,opacity);
        for (unsigned y=0;y<kH;y++) for(unsigned x=0;x<kW;x++) {
            unsigned off=y*kStride+4*x;
            for (unsigned c=0;c<3;c++) {
                auto over=[c](const uint8_t *p,unsigned bg,unsigned a=255) {
                    unsigned alpha=(p[3]*a+127)/255;
                    return (p[c]*a+127)/255+(bg*(255-alpha)+127)/255;
                };
                unsigned value=app[off+c];
                if (y<48 && first) value=over(status.data()+off,value);
                value=over(fg.data()+off,value,opacity);
                if (y<48 && !first) value=over(status.data()+off,value);
                if (y>=kH-height) value=over(taskbar.data()+(off-(kH-height)*kStride),value);
                assert(out[64+off+2-c]==value);
            }
            assert(out[64+off+3]==255);
        }
        for (unsigned i=0;i<64;i++) assert(out[i]==0xcd && out[out.size()-1-i]==0xcd);
    }
    puts("PASS seven opacity levels, both bar orders and premultiplied alpha");
#endif
#ifdef H4_TEST_KEYBOARD
    // A row-varying pattern catches reading from display y instead of layer y.
    for (unsigned y=0;y<2000;y++) {
        for (unsigned x=0;x<kW;x++) {
            auto *p=fg.data()+y*kStride+x*4;
            unsigned a=(x+y*13)%256;
            p[3]=a;
            for (unsigned c=0;c<3;c++) p[c]=(y*47+c*83+x)%(a+1);
        }
    }
    for (unsigned top : {48u,79u,804u,2047u,kH,kH+1}) {
        const unsigned bar=top==kH ? 1814 : top>kH ? 1796 : 1780;
        std::fill(out.begin(),out.end(),0xcd);
        paint.Draw(out.data()+64,wall.data(),app.data(),status.data(),taskbar.data(),
                   top>=kH ? nullptr : fg.data(),top,bar);
        for (unsigned y=0;y<kH;y++) for(unsigned x=0;x<kW;x++) {
            unsigned off=y*kStride+4*x;
            for (unsigned c=0;c<3;c++) {
                auto over=[c](const uint8_t *p,unsigned bg) {
                    return p[c]+(bg*(255-p[3])+127)/255;
                };
                unsigned value=over(app.data()+off,wall[y*kWallStride+4*x+c]);
                if (y>=top) value=over(fg.data()+(off-top*kStride),value);
                if (y<48) value=over(status.data()+off,value);
                if (y>=bar) value=over(taskbar.data()+(off-bar*kStride),value);
                assert(out[64+off+2-c]==value);
            }
            assert(out[64+off+3]==255);
        }
        for (unsigned i=0;i<64;i++) assert(out[i]==0xcd && out[out.size()-1-i]==0xcd);
    }
    puts("PASS keyboard, clipped slide, last row and compact return to Home");
#endif
#endif
}
