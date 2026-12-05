// Cut-down of the reproducer attached to OSGeo/gdal#15571.
// Worker threads use only the GDAL API, each on its own GDALDataset; the
// original also called netCDF-C directly from the workers, which no GDAL
// lock can serialise. netCDF-C is used only in main(), before and after the
// threads run.
//
// Usage: nc_mt_repro NEW_DIR [WORKERS=4] [ROUNDS=20] [OPS=rmu]
//   r  raster read: GetMetadata(), GetMetadataItem("NETCDF_DIM_time"), RasterIO
//   m  multidim read: OpenMDArray, GetSpatialRef, GetNoDataValue
//   u  update a per-worker copy: SetMetadataItem (dataset and band), SetUnit
#include <gdal_priv.h>
#include <gdal_multidim_cpp.h>
#include <netcdf.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <random>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace fs = std::filesystem;

namespace
{
using Dataset = std::unique_ptr<GDALDataset, decltype(&GDALClose)>;

void Require(bool ok, const std::string &what)
{
    if (!ok)
        throw std::runtime_error(what);
}

void CheckNc(int status)
{
    if (status != NC_NOERR)
        throw std::runtime_error(nc_strerror(status));
}

void PutText(int nc, int var, const char *key, const char *value)
{
    CheckNc(nc_put_att_text(nc, var, key, strlen(value), value));
}

// Same file as the original: sample(time=2, lat=2, lon=2), CF grid mapping.
void CreateRaster(const fs::path &path)
{
    int nc;
    CheckNc(nc_create(path.c_str(), NC_NOCLOBBER | NC_NETCDF4, &nc));
    PutText(nc, NC_GLOBAL, "Conventions", "CF-1.8");
    const char *names[] = {"time", "lat", "lon"};
    const char *units[] = {"hours since 2020-01-01 00:00:00", "degrees_north",
                           "degrees_east"};
    int dims[3], coords[3];
    for (int i = 0; i < 3; ++i)
    {
        CheckNc(nc_def_dim(nc, names[i], 2, &dims[i]));
        CheckNc(nc_def_var(nc, names[i], NC_DOUBLE, 1, &dims[i], &coords[i]));
        PutText(nc, coords[i], "units", units[i]);
    }
    int crs, var;
    CheckNc(nc_def_var(nc, "crs", NC_INT, 0, nullptr, &crs));
    PutText(nc, crs, "grid_mapping_name", "latitude_longitude");
    const double a = 6378137.0, rf = 298.257223563;
    CheckNc(nc_put_att_double(nc, crs, "semi_major_axis", NC_DOUBLE, 1, &a));
    CheckNc(nc_put_att_double(nc, crs, "inverse_flattening", NC_DOUBLE, 1, &rf));
    CheckNc(nc_def_var(nc, "sample", NC_FLOAT, 3, dims, &var));
    PutText(nc, var, "grid_mapping", "crs");
    PutText(nc, var, "units", "m");
    CheckNc(nc_enddef(nc));
    const double cv[3][2] = {{0, 6}, {50, 51}, {10, 11}};
    for (int i = 0; i < 3; ++i)
        CheckNc(nc_put_var_double(nc, coords[i], cv[i]));
    const float v[8] = {1, 2, 3, 4, 5, 6, 7, 8};
    CheckNc(nc_put_var_float(nc, var, v));
    CheckNc(nc_close(nc));
}

Dataset Open(const std::string &path, unsigned flags)
{
    const char *drivers[] = {"netCDF", nullptr};
    Dataset ds(GDALDataset::Open(path.c_str(), flags | GDAL_OF_VERBOSE_ERROR,
                                 drivers),
               GDALClose);
    Require(ds != nullptr, "open " + path);
    return ds;
}

struct Snapshot
{
    std::array<std::string, 2> times;
    std::array<std::array<float, 4>, 2> pixels;
    bool operator==(const Snapshot &) const = default;
};

std::string Describe(const Snapshot &s)
{
    std::string out;
    for (int i = 0; i < 2; ++i)
    {
        out += " band" + std::to_string(i + 1) + " t=" + s.times[i] + " [";
        for (float v : s.pixels[i])
            out += std::to_string(static_cast<int>(v)) + " ";
        out += "]";
    }
    return out;
}

void RequireSame(const Snapshot &got, const Snapshot &want, const char *what)
{
    Require(got == want, std::string(what) + ": got" + Describe(got) +
                             " want" + Describe(want));
}

Snapshot ReadRaster(GDALDataset &ds)
{
    Require(ds.GetRasterCount() == 2, "band count");
    Snapshot s;
    for (int i = 0; i < 2; ++i)
    {
        GDALRasterBand *band = ds.GetRasterBand(i + 1);
        Require(band->GetMetadata() != nullptr, "band metadata");
        const char *t = band->GetMetadataItem("NETCDF_DIM_time");
        Require(t != nullptr, "NETCDF_DIM_time");
        s.times[i] = t;
        Require(band->RasterIO(GF_Read, 0, 0, 2, 2, s.pixels[i].data(), 2, 2,
                               GDT_Float32, 0, 0, nullptr) == CE_None,
                "RasterIO");
    }
    return s;
}

void ReadArray(const fs::path &path)
{
    auto ds = Open(path.string(), GDAL_OF_MULTIDIM_RASTER);
    auto group = ds->GetRootGroup();
    Require(group != nullptr, "root group");
    const char *options[] = {"USE_DEFAULT_FILL_AS_NODATA=YES", nullptr};
    auto array = group->OpenMDArray("sample", options);
    Require(array != nullptr, "OpenMDArray");
    auto srs = array->GetSpatialRef();
    Require(srs != nullptr && srs->IsGeographic(), "array SRS");
    bool has_fill = false;
    array->GetNoDataValueAsDouble(&has_fill);
    Require(has_fill, "array nodata");
}

// Returns how many SetMetadataItem() calls returned CE_Failure although the
// value was written (checked by reopening with GDAL).
int Update(const fs::path &src, const fs::path &copy, int round)
{
    fs::copy_file(src, copy, fs::copy_options::overwrite_existing);
    const std::string expected = "round_" + std::to_string(round);
    int bad_status = 0;
    {
        auto ds = Open(copy.string(), GDAL_OF_RASTER | GDAL_OF_UPDATE);
        if (ds->SetMetadataItem("NC_GLOBAL#test_global", expected.c_str()) !=
            CE_None)
            ++bad_status;
        if (ds->GetRasterBand(1)->SetMetadataItem("test_band",
                                                  expected.c_str()) != CE_None)
            ++bad_status;
        Require(GDALClose(ds.release()) == CE_None, "close update");
    }
    {
        auto ds = Open(copy.string(), GDAL_OF_MULTIDIM_RASTER | GDAL_OF_UPDATE);
        auto array = ds->GetRootGroup()->OpenMDArray("sample");
        Require(array != nullptr && array->GetUnit() == "m", "unit before");
        Require(array->SetUnit(""), "SetUnit");
    }
    {
        auto ds = Open(copy.string(), GDAL_OF_RASTER);
        const char *g = ds->GetMetadataItem("NC_GLOBAL#test_global");
        const char *b = ds->GetRasterBand(1)->GetMetadataItem("test_band");
        Require(g && expected == g && b && expected == b,
                "metadata write did not persist");
    }
    return bad_status;
}

std::atomic<int> g_errors{0};

void CPL_STDCALL CountingHandler(CPLErr cls, CPLErrorNum num, const char *msg)
{
    ++g_errors;
    fprintf(stderr, "GDAL %s %d: %s\n", cls == CE_Warning ? "Warning" : "ERROR",
            num, msg);
}
}  // namespace

int main(int argc, char **argv)
{
    try
    {
        Require(argc >= 2 && argc <= 5,
                "usage: nc_mt_repro NEW_DIR [WORKERS] [ROUNDS] [OPS=rmu]");
        const fs::path dir = fs::absolute(argv[1]);
        const int workers = argc > 2 ? std::stoi(argv[2]) : 4;
        const int rounds = argc > 3 ? std::stoi(argv[3]) : 20;
        const std::string ops = argc > 4 ? argv[4] : "rmu";
        Require(fs::create_directory(dir), "output directory must be new");

        GDALAllRegister();
        CPLSetConfigOption("GDAL_PAM_ENABLED", "NO");
        CPLSetErrorHandler(CountingHandler);

        const fs::path raster = dir / "raster.nc";
        CreateRaster(raster);
        const Snapshot baseline = ReadRaster(*Open(raster.string(), GDAL_OF_RASTER));

        std::vector<std::string> errors(workers);
        std::vector<int> bad_status(workers);
        {
            std::vector<std::jthread> threads;
            for (int w = 0; w < workers; ++w)
                threads.emplace_back(
                    [&, w]
                    {
                        try
                        {
                            const fs::path copy =
                                dir / ("update_" + std::to_string(w) + ".nc");
                            std::mt19937 rng(42 + w);
                            for (int round = 0; round < rounds; ++round)
                            {
                                std::string order = ops;
                                std::shuffle(order.begin(), order.end(), rng);
                                for (char op : order)
                                {
                                    if (op == 'r')
                                    {
                                        auto a = Open(raster.string(), GDAL_OF_RASTER);
                                        auto b = Open(raster.string(), GDAL_OF_RASTER);
                                        RequireSame(ReadRaster(*b), baseline, "read b");
                                        b.reset();
                                        RequireSame(ReadRaster(*a), baseline,
                                                    "read a after closing b");
                                    }
                                    else if (op == 'm')
                                        ReadArray(raster);
                                    else if (op == 'u')
                                        bad_status[w] += Update(raster, copy, round);
                                }
                            }
                        }
                        catch (const std::exception &e)
                        {
                            errors[w] = e.what();
                        }
                    });
        }

        int failed = 0, bad = 0;
        for (int w = 0; w < workers; ++w)
        {
            bad += bad_status[w];
            if (!errors[w].empty())
            {
                ++failed;
                fprintf(stderr, "worker %d: %s\n", w, errors[w].c_str());
            }
        }
        printf("%s: workers=%d rounds=%d ops=%s gdal_errors=%d "
               "SetMetadataItem_CE_Failure_but_written=%d\n",
               failed ? "FAIL" : "PASS", workers, rounds, ops.c_str(),
               g_errors.load(), bad);
        return failed ? 1 : 0;
    }
    catch (const std::exception &e)
    {
        fprintf(stderr, "FAIL: %s\n", e.what());
        return 1;
    }
}
