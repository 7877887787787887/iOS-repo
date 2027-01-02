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
#ifdef H4_TEST_LIFT
    for (unsigned y0 : {1780u, 1814u}) for (unsigned rows : {234u, 268u}) {
        if (y0+rows > kH) continue;
        std::fill(out.begin(),out.end(),0xcd);
        const bool raised = y0+rows < kH;
        const auto start = std::chrono::steady_clock::now();
        PaintBars(out.data()+64, app.data(), status.data(), taskbar.data(), rows, raised);
        const auto elapsed = std::chrono::steady_clock::now()-start;
        for (unsigned y=0; y<kH; ++y) {
            const auto *fg = y < 48 ? status.data()+y*kStride :
                y>=y0 && y<y0+rows ? taskbar.data()+(y-y0)*kStride : nullptr;
            for (unsigned x=0; x<kStride; x+=4) {
                unsigned offset = y*kStride+x;
                for (unsigned c=0; c<3; ++c) {
                    unsigned v = app[offset+c];
                    if (fg) v = fg[x+c] + (v*(255-fg[x+3])+127)/255;
                    assert(out[64+offset+2-c] == v);
                }
                assert(out[64+offset+3] == 255);
            }
        }
        for (unsigned i=0; i<64; ++i) assert(out[i]==0xcd && out[out.size()-1-i]==0xcd);
        printf("PASS taskbar y=%u rows=%u, panel and guards, draw %.3f ms\n",
               y0, rows, std::chrono::duration<double,std::milli>(elapsed).count());
    }
#endif
    const float cases[][4] = {{0,0,2160,2400}, {91.25f, 1.5f, 1932.7f, 2396.2f},
                              {2159,2399,2160,2400}, {0,0,1,1}};
    for(auto& s : cases) {
        assert(paint.Setup(s[0],s[1],s[2],s[3]));
        const auto start=std::chrono::steady_clock::now();
        paint.Draw(out.data()+64,wall.data(),app.data(),status.data(),taskbar.data());
        const auto elapsed=std::chrono::steady_clock::now()-start;
#ifdef H4_TEST_HOME_BAND
        // Recompute from both source rows, independently of band and row reuse.
        // A transparent foreground forces the original transition path.
        std::vector<uint8_t> transparent(kH*kStride), reference(out.size(),0xcd);
        paint.Draw(reference.data()+64,wall.data(),app.data(),status.data(),taskbar.data(),
                   transparent.data());
        assert(out == reference);
        // Same addresses, new wallpaper contents. No frame may use stale rows.
        for (auto& byte : wall) byte ^= 51;
        paint.Draw(out.data()+64,wall.data(),app.data(),status.data(),nullptr);
        paint.Draw(reference.data()+64,wall.data(),app.data(),status.data(),nullptr,
                   transparent.data());
        assert(out == reference);
        for (auto& byte : wall) byte ^= 51;
        paint.Draw(out.data()+64,wall.data(),app.data(),status.data(),taskbar.data());
        puts("PASS identical Home pixels and guards including changed input and absent taskbar");
#endif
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
#ifdef H4_TEST_SOLID
    constexpr bool positions[] = {false, true};
#else
    constexpr bool positions[] = {false};
#endif
#ifdef H4_TEST_FLAT_FADE
    const auto mixed = fg;
    // Put periodic rows on either side of both bar boundaries. The last
    // color lane of row 50 deliberately invalidates its repeated pattern.
    for (auto y : {0u,47u,48u,49u,50u,1779u,1780u,1813u,1814u,2047u})
        for (unsigned j=16;j<kStride;++j)
            fg[y*kStride+j]=fg[y*kStride+(j%16)];
    fg[51*kStride-2] = fg[51*kStride-2] ? fg[51*kStride-2]-1 : 1;
#endif
    for (bool raised : positions) for (unsigned opacity : {0u, 1u, 64u, 127u, 192u, 254u, 255u}) {
        const bool first = opacity & 1;
        const unsigned height = first || raised ? 234 : 268;
        const unsigned bar_top = kH-height-(raised ? 34 : 0);
        std::fill(out.begin(),out.end(),0xcd);
#ifdef H4_TEST_FLAT_FADE
        const auto seen =
#endif
        OverlayPanel(out.data()+64,app.data(),fg.data(),status.data(),taskbar.data(),
#ifdef H4_TEST_PARALLEL_FADE
                     height,first,opacity,raised,&paint.worker);
        std::vector<uint8_t> serial(out.size(),0xcd);
        OverlayPanel(serial.data()+64,app.data(),fg.data(),status.data(),taskbar.data(),
                     height,first,opacity,raised);
        assert(out==serial);
#elif defined(H4_TEST_SOLID)
                     height,first,opacity,raised);
#else
                     height,first,opacity);
#endif
#ifdef H4_TEST_FLAT_FADE
        assert(seen == (opacity == 255 ? 0u : (bar_top == 1814 ? 5u : 3u)));
#endif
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
                if (y>=bar_top && y<bar_top+height)
                    value=over(taskbar.data()+(off-bar_top*kStride),value);
                assert(out[64+off+2-c]==value);
            }
            assert(out[64+off+3]==255);
        }
        for (unsigned i=0;i<64;i++) assert(out[i]==0xcd && out[out.size()-1-i]==0xcd);
    }
#ifdef H4_TEST_PARALLEL_FADE
    puts("PASS parallel fade matches serial fallback including bar positions and guards");
#endif
#ifdef H4_TEST_FLAT_FADE
    fg=mixed;
    puts("PASS repeated vector rows, single-lane tail mismatch and both bar boundaries");
#endif
    puts("PASS seven opacity levels, both bar orders and premultiplied alpha");
#endif
#ifdef H4_TEST_SCALE
    LaunchScale scale{};
    assert(!scale.Setup(-1,0,1537,2048,1));
    assert(!scale.Setup(0,0,1536,2049,1));
    assert(!scale.Setup(3,4,1534,2044,1));
    assert(!scale.Setup(195,260,1341,1788,1));
    assert(!scale.Setup(100,4,1436,2044,1));
    for(float a : {-0.1f, 1.1f, std::numeric_limits<float>::quiet_NaN()})
        assert(!scale.Setup(0,0,1536,2048,a));
    struct Case { unsigned x,y; float opacity; bool flat=false, lower=false; float low_alpha=1.f; };
    const auto original=fg;
    for (Case s : {Case{192,256,0.f}, {183,244,.39f}, {10,13,1.f}, {1,1,.92f}, {0,0,.5f}
#ifdef H4_TEST_SOLID
                   ,{3,4,1.f,false,true}, {1,2,1.f,true,true}, {183,244,.47f,true}, {6,8,1.f,true}
#endif
#ifdef H4_TEST_RESTORE
                   ,{148,198,.5f,true,true,.5f}, {183,244,.2f,false,true,.8f},
                    {1,1,.8f,true,true,0.f}, {0,0,0.f,false,true,1.f}
#endif
                  }) {
        if (s.flat) {
            for (unsigned i=0;i<fg.size();i+=4) {
                fg[i]=42;fg[i+1]=84;fg[i+2]=127;fg[i+3]=s.lower?153:255;
            }
            // A lone changed pixel near either end must defeat the flat row test.
            fg[100*kStride-4]=142;
            fg[1800*kStride+5]=3;
        }
        assert(scale.Setup(s.x,s.y,kW-s.x,kH-s.y,s.opacity));
#ifdef H4_TEST_RESTORE
        LaunchScale low_scale{};
        assert(low_scale.Setup(s.x,s.y,kW-s.x,kH-s.y,s.low_alpha));
#endif
        std::fill(out.begin(),out.end(),0xcd);
        const auto start=std::chrono::steady_clock::now();
        paint.Draw(out.data()+64,wall.data(),app.data(),status.data(),taskbar.data(),
#ifdef H4_TEST_RESTORE
                   fg.data(),0,1780,&scale,s.lower?original.data():nullptr,&low_scale);
#elif defined(H4_TEST_SOLID)
                   fg.data(),0,1780,&scale,s.lower?original.data():nullptr);
#else
                   fg.data(),0,1780,&scale);
#endif
        const auto elapsed=std::chrono::steady_clock::now()-start;
        int worst=0;
        for (unsigned y=0;y<kH;y++) for (unsigned x=0;x<kW;x++) {
            const unsigned off=y*kStride+4*x;
            double src[4]{}, lower[3]{};
            bool covered=false;
            if (x>=s.x && x<kW-s.x && y>=s.y && y<kH-s.y) {
                double sx=(x-s.x+.5)*kW/(kW-2*s.x)-.5;
                double sy=(y-s.y+.5)*kH/(kH-2*s.y)-.5;
                unsigned ix=std::min(kW-2,unsigned(sx)), iy=std::min(kH-2,unsigned(sy));
                double fx=sx-ix, fy=sy-iy;
                auto sample=[&](const uint8_t *buf,unsigned c) {
                    auto p=buf+iy*kStride+4*ix;
                    return (p[c]*(1-fx)+p[c+4]*fx)*(1-fy)+
                           (p[c+kStride]*(1-fx)+p[c+4+kStride]*fx)*fy;
                };
                for(unsigned c=0;c<4;c++) src[c]=s.opacity*sample(fg.data(),c);
                covered=s.lower;
                if (covered) for(unsigned c=0;c<3;c++) lower[c]=sample(original.data(),c);
            }
            for (unsigned c=0;c<3;c++) {
                auto over=[c](const uint8_t *p,double bg) {
                    return p[c]+bg*(255-p[3])/255.;
                };
                double v=over(app.data()+off,wall[y*kWallStride+4*x+c]);
                if (covered) v=lower[c]*s.low_alpha+v*(1.-s.low_alpha);
                v=src[c]+v*(255-src[3])/255.;
                if (y<48) v=over(status.data()+off,v);
                if (y>=1780) v=over(taskbar.data()+(off-1780*kStride),v);
                worst=std::max(worst,std::abs(int(std::lround(v))-out[64+off+2-c]));
            }
            assert(out[64+off+3]==255);
        }
        for (unsigned i=0;i<64;i++) assert(out[i]==0xcd && out[out.size()-1-i]==0xcd);
        printf("Scaled frame at %u, %u maximum channel error %d, draw %.3f ms\n",
               s.x,s.y,worst,std::chrono::duration<double,std::milli>(elapsed).count());
        assert(worst<=4);
    }
    fg=original;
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
